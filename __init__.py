import logging
import math

import torch
import torch.nn.functional as F

import comfy.sd
import comfy.utils
import folder_paths
import nodes
from comfy_api.latest import io, ui

from . import engine

FIT_MODES = ["fit", "crop (legacy)"]
NEGATIVE_MODES = ["zero (CFG 1)", "grounded (CFG > 1)"]
POSITIONS = ["aligned (trained)", "beside (right of target)", "bag of features"]
USES = ["grounding + pixels", "grounding only", "pixels only"]
SCENE_FITS = ["crop to fill", "fit inside"]
STITCH_PAIRS = 32
SAM_CHECKPOINT = "sam3.1_multiplex_fp16.safetensors"
SAM_MISSING = f"{SAM_CHECKPOINT} (not installed)"
START_LATENTS = ["input latent", "scene", "identity", "reference_1", "reference_2", "reference_3", "reference_4"]
# Default per-layer weights of Conditioning Krea2 Rebalance by nova452
# (https://github.com/nova452/ComfyUI-ConditioningKrea2Rebalance, Apache-2.0).
REBALANCE_WEIGHTS = [1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 2.5, 5.0, 1.1, 4.0, 1.0]


def rebalance_conditioning(conditioning, multiplier):
    # Krea 2 conditioning concatenates 12 text encoder layer taps; each tap gets its own weight.
    out = []
    for cond, extras in conditioning:
        gains = torch.tensor(REBALANCE_WEIGHTS, dtype=cond.dtype, device=cond.device) * multiplier
        out.append([(cond.unflatten(-1, (len(REBALANCE_WEIGHTS), -1)) * gains[:, None]).flatten(-2), extras.copy()])
    return out


class Krea2EditPrep:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "model": ("MODEL", {"tooltip": "Krea 2 with an edit LoRA (identity or general) applied"}),
                "clip": ("CLIP",),
                "vae": ("VAE",),
                "latent": ("LATENT", {"tooltip": "the same latent you feed KSampler.latent_image"}),
                "prompt": ("STRING", {"multiline": True, "default": ""}),
                "grounding_px": ("INT", {"default": 1024, "min": 0, "max": 4096, "step": 64,
                                         "tooltip": "size the text encoder sees of each image, at most the area of a square with this side: lower = stronger edit adherence, higher = stronger identity; 0 = native"}),
                "fit_mode": (FIT_MODES, {"default": "fit"}),
                "image_boost": ("FLOAT", {"default": 1.0, "min": 0.0, "max": 1000.0, "step": 0.01, "round": 0.001,
                                          "tooltip": "fidelity to image; 0 leaves image out"}),
                "image_b_boost": ("FLOAT", {"default": 1.0, "min": 0.0, "max": 1000.0, "step": 0.01, "round": 0.001,
                                            "tooltip": "fidelity to image_b; 0 leaves image_b out"}),
                "negative": (NEGATIVE_MODES, {"default": NEGATIVE_MODES[0],
                                              "tooltip": "grounded = empty prompt on the same images, the trained unconditional for CFG > 1"}),
                "image_position": (POSITIONS, {"default": POSITIONS[0],
                                               "tooltip": "aligned = pinned to the output layout; beside = identity without the layout pin, "
                                                          "restages more freely; bag of features = experimental"}),
                "image_b_position": (POSITIONS, {"default": POSITIONS[1],
                                                 "tooltip": "beside keeps the person's identity but copies much less of the photo's pose and lighting"}),
            },
            "optional": {
                "image": ("IMAGE", {"tooltip": "scene, or the only reference"}),
                "image_b": ("IMAGE", {"tooltip": "subject; used as the only reference when image is absent"}),
                "image_mask": ("MASK", {"tooltip": "region of image its boost applies to, e.g. a face; "
                                                   "used only when image is the only reference"}),
                "image_b_mask": ("MASK", {"tooltip": "region of image_b its boost applies to, e.g. the face"}),
                "rebalance": ("BOOLEAN", {"default": False,
                                          "tooltip": "applies Conditioning Krea2 Rebalance's default per-layer weights to positive and a grounded negative"}),
                "rebalance_multiplier": ("FLOAT", {"default": 1.0, "min": 0.0, "max": 10.0, "step": 0.05,
                                                   "tooltip": "scales every layer; about 0.7-0.8 with the V2 LoRAs, 1.0 with the V1.2 LoRA or no edit LoRA"}),
                "image_use": (USES, {"default": USES[0],
                                     "tooltip": "grounding = the text encoder sees the image (objects, outfit, scene, by meaning); "
                                                "pixels = the image itself goes into the model (faces, layout when aligned)"}),
                "image_b_use": (USES, {"default": USES[0], "tooltip": "the same choice for image_b"}),
                # web/invert.js shows these as a switch beside the mask's socket.
                "invert_image_mask": ("BOOLEAN", {"default": False, "tooltip": "use what is outside the mask instead"}),
                "invert_image_b_mask": ("BOOLEAN", {"default": False, "tooltip": "use what is outside the mask instead"}),
            },
        }

    RETURN_TYPES = ("MODEL", "CONDITIONING", "CONDITIONING")
    RETURN_NAMES = ("model", "positive", "negative")
    FUNCTION = "prep"
    CATEGORY = "krea2/gg"
    DESCRIPTION = ("Prepares model and conditioning for KSampler from zero, one or two reference images: "
                   "no image = plain text-to-image, one image = single-reference edit, "
                   "two = scene + subject. A boost of 0 leaves that image out.")

    def prep(self, model, clip, vae, latent, prompt, grounding_px, fit_mode, image_boost, image_b_boost,
             negative, image_position, image_b_position,
             image=None, image_b=None, image_mask=None, image_b_mask=None, rebalance=False, rebalance_multiplier=1.0,
             image_use=USES[0], image_b_use=USES[0], invert_image_mask=False, invert_image_b_mask=False):
        image_mask, image_b_mask = inverted(image_mask, invert_image_mask), inverted(image_b_mask, invert_image_b_mask)
        # A boost of 0 leaves the image out. The engine reads the second image only together
        # with the first, so a lone image moves up, in the grounding and in the source.
        refs = [(ref, boost, mask, position, use) for ref, boost, mask, position, use in
                ((image, image_boost, image_mask, image_position, image_use),
                 (image_b, image_b_boost, image_b_mask, image_b_position, image_b_use))
                if ref is not None and boost > 0]
        grounded = [ref[0] for ref in refs if ref[4] != USES[2]]
        refs = [ref for ref in refs if ref[4] != USES[1]]
        (first, first_boost, *_), (second, second_boost, *_) = (refs + [(None, 1.0, None, None, None)] * 2)[:2]

        positive = engine.grounded_encode(clip, prompt, grounded, grounding_px)
        if rebalance:
            positive = rebalance_conditioning(positive, rebalance_multiplier)
        if negative == NEGATIVE_MODES[1]:
            negative = engine.grounded_encode(clip, "", grounded, grounding_px)
            if rebalance:
                negative = rebalance_conditioning(negative, rebalance_multiplier)
        else:
            negative = nodes.ConditioningZeroOut().zero_out(positive)[0]

        # Without a reference the source patch would add a blank source image.
        if first is None:
            return (model, positive, negative)

        # The engine's ref_boost and ref_position apply to the last reference, the _a ones to the first of two.
        ref_boost, ref_boost_a = (second_boost, first_boost) if second is not None else (first_boost, 1.0)
        # The engine masks only the last reference's boost. Load Image's MASK is empty when nothing
        # is painted, which would cancel the boost, so an empty mask means the whole image.
        mask = refs[-1][2]
        if mask is not None and not mask.any():
            mask = None
        model = engine.patch_model(model, vae, latent, first, second, fit_mode, ref_boost, ref_boost_a, mask,
                                   refs[-1][3], refs[0][3])
        return (model, positive, negative)


def mask_box(image, mask):
    # Load Image's MASK is empty when nothing is painted; that means the whole image.
    # So does an empty mask with its invert switch on: every value 1.
    if mask is None or bool((mask == 1).all()):
        return None
    # A batch of images with a mask each shares one box, the one that holds every mask: the crops must be one size.
    mask = mask.reshape(-1, mask.shape[-2], mask.shape[-1])
    if mask.shape[0] != image.shape[0]:
        mask = mask[:1]
    if mask.shape[-2:] != image.shape[1:3]:
        mask = F.interpolate(mask[None], size=image.shape[1:3], mode="bilinear")[0]
    ys, xs = torch.nonzero(mask.amax(0) > 0.5, as_tuple=True)
    if ys.numel() == 0:
        return None
    return mask, int(ys.min()), int(ys.max()) + 1, int(xs.min()), int(xs.max()) + 1


def inverted(mask, invert):
    return 1.0 - mask if mask is not None and invert else mask


def painted(mask):
    # Not when every value is 1: that is an empty mask with its invert switch on.
    return mask is not None and bool(mask.any()) and not bool((mask == 1).all())


def cut_out(image, mask):
    # The masked area on grey, cropped to it: the text encoder sees the jacket, not who wears it.
    # Returns the image, the area of the original it uses as a mask, and that mask cropped as the image is (None = all of it).
    box = mask_box(image, mask)
    if box is None:
        return image, torch.ones(image.shape[:3]), None
    mask, y0, y1, x0, x1 = box
    cut = torch.lerp(torch.full_like(image[..., :3], 0.5), image[..., :3], mask.to(image)[..., None])
    return cut[:, y0:y1, x0:x1], mask, mask[:, y0:y1, x0:x1]


def identity_crop(image, mask):
    # The mask's box grown to head and shoulders, surroundings kept: a head alone gives a weaker likeness.
    box = mask_box(image, mask)
    used = torch.ones(image.shape[:3])
    if box is None:
        return image, used
    _, y0, y1, x0, x1 = box
    h, w = y1 - y0, x1 - x0
    y0, x0 = max(0, y0 - h // 10), max(0, x0 - w // 4)
    used = torch.zeros_like(used)
    used[:, y0:y1 + h, x0:x1 + w // 4] = 1
    return image[:, y0:y1 + h, x0:x1 + w // 4], used


def keep_mask(image, mask, keep, sam_checkpoint, sam):
    # A painted mask wins; otherwise SAM 3 finds what the text names. sam holds the loaded checkpoint
    # for the rest of this run of the node.
    if painted(mask) or not keep.strip():
        return mask
    if not sam:
        path = folder_paths.get_full_path("checkpoints", sam_checkpoint)
        if path is None:
            # A workflow saved elsewhere can name a file or folder this install doesn't have: any SAM 3 checkpoint will do.
            installed = [name for name in folder_paths.get_filename_list("checkpoints") if "sam3" in name.lower()]
            if not installed:
                raise ValueError("Krea2 Compose: the keep fields need a SAM 3 checkpoint and none is installed. Download "
                                 f"{SAM_CHECKPOINT} from huggingface.co/Comfy-Org/sam3.1 (folder checkpoints) into "
                                 "ComfyUI/models/checkpoints and restart ComfyUI, or clear the keep fields.")
            path = folder_paths.get_full_path("checkpoints", installed[0])
        sam.extend(comfy.sd.load_checkpoint_guess_config(path, output_vae=False,
                                                         embedding_directory=folder_paths.get_folder_paths("embeddings"))[:2])
    sam_model, sam_clip = sam
    conditioning = sam_clip.encode_from_tokens_scheduled(sam_clip.tokenize(keep))
    mask = nodes.NODE_CLASS_MAPPINGS["SAM3_Detect"].execute(sam_model, image, conditioning=conditioning).result[0]
    if not mask.any():
        logging.warning(f'Krea2 Compose: SAM found no "{keep}"; using the whole image.')
    return mask


def scale_spans(conditioning, spans):
    # A reference's strength scales its own tokens in the conditioning.
    out = []
    for cond, extras in conditioning:
        cond = cond.clone()
        for start, end, strength in spans:
            cond[:, start:end] *= strength
        out.append([cond, extras])
    return out


def crop_to_shape(image, h, w):
    # Centre crop to the picture's proportions. A scene of another shape covers only a band of the
    # picture, and the model fills the rest from the other images.
    ih, iw = image.shape[1:3]
    ch, cw = min(ih, round(iw * h / w)), min(iw, round(ih * w / h))
    y0, x0 = (ih - ch) // 2, (iw - cw) // 2
    return image[:, y0:y0 + ch, x0:x0 + cw]


def image_latent(image, vae, latent):
    # The image centre-cropped to the latent's proportions and encoded at its size, to start sampling from.
    h, w = latent["samples"].shape[-2:]
    pixels = comfy.utils.common_upscale(crop_to_shape(image, h, w)[..., :3].movedim(-1, 1), w * 8, h * 8, "lanczos", "disabled")
    samples = vae.encode(pixels.movedim(1, -1))
    return {"samples": comfy.utils.repeat_to_batch_size(samples, latent["samples"].shape[0])}


class Krea2Compose:
    @classmethod
    def INPUT_TYPES(cls):
        optional = {
            "scene": ("IMAGE", {"tooltip": "the place; its layout is kept"}),
            "identity": ("IMAGE", {"tooltip": "the person to keep: a portrait, or a character sheet with head as the keep word"}),
            "identity_mask": ("MASK", {"tooltip": "the part to use, as painted; everything else is hidden. Paint the head with hair and "
                                                   "shoulders: the face alone gives a weaker likeness. A painted mask wins over identity_keep"}),
            "identity_keep": ("STRING", {"default": "", "tooltip": "instead of a mask: what SAM should find, e.g. head; the node keeps the head and shoulders around it"}),
        }
        for i in range(1, 5):
            optional[f"reference_{i}"] = ("IMAGE", {"tooltip": "an outfit, object or animal to include; its layout is free"})
            optional[f"reference_{i}_mask"] = ("MASK", {"tooltip": "the part to use; everything else is hidden. "
                                                                 "Mask the clothes when someone else wears them. A painted mask wins over the keep word"})
            optional[f"reference_{i}_strength"] = ("FLOAT", {"default": 1.0, "min": 0.0, "max": 1000.0, "step": 0.01, "round": 0.001,
                                                             "tooltip": "how much this reference counts: below 1 it is followed more loosely, "
                                                                        "above about 2 nothing more changes; 0 leaves it out"})
            optional[f"reference_{i}_keep"] = ("STRING", {"default": "", "tooltip": "instead of a mask: what SAM should find, "
                                                                                    "e.g. dog, or jacket, jeans, boots"})
        optional["scene_fit"] = (SCENE_FITS, {"default": SCENE_FITS[0],
                                              "tooltip": "crop to fill = the scene is cropped to the picture's shape and covers it; "
                                                         "fit inside = the whole scene is kept and the model invents the rest"})
        # SAM 3 files first; with none installed the first entry says so, and web/compose.js shows what to download.
        checkpoints = sorted(folder_paths.get_filename_list("checkpoints"), key=lambda name: "sam3" not in name.lower())
        if not checkpoints or "sam3" not in checkpoints[0].lower():
            checkpoints.insert(0, SAM_MISSING)
        optional["sam_checkpoint"] = (checkpoints, {"tooltip": "the SAM 3 checkpoint the keep fields use, from models/checkpoints; "
                                                               "loaded only when a keep field is filled in"})
        optional["enable_node"] = ("BOOLEAN", {"default": True, "label_on": "enabled", "label_off": "disabled",
                                               "tooltip": "disabled = plain text-to-image: the images are ignored, the model passes "
                                                          "through unchanged and the prompt is encoded as text only"})
        optional["rebalance"] = ("FLOAT", {"default": 0.0, "min": 0.0, "max": 10.0, "step": 0.05,
                                           "tooltip": "0 = off. Otherwise Conditioning Krea2 Rebalance's default per-layer weights times "
                                                      "this, on positive and negative; about 0.7-0.8 with the V2 LoRAs, 1.0 with V1.2"})
        optional["start_latent"] = (START_LATENTS, {"default": START_LATENTS[0],
                                                    "tooltip": "what the latent output holds: the latent you connected, or one of the images "
                                                               "cropped to its size and encoded, to start sampling from that image "
                                                               "(lower the sampler's denoise, e.g. 0.75)"})
        # web/invert.js shows these as a switch beside the mask's socket.
        for name in ("identity_mask", *(f"reference_{i}_mask" for i in range(1, 5))):
            optional[f"invert_{name}"] = ("BOOLEAN", {"default": False, "tooltip": "use what is outside the mask instead"})
        return {
            "required": {
                "model": ("MODEL", {"tooltip": "Krea 2 with an edit LoRA (identity or general) applied"}),
                "clip": ("CLIP",),
                "vae": ("VAE",),
                "latent": ("LATENT", {"tooltip": "sets the picture's size, usually an Empty Latent. Connect this node's latent "
                                                 "output, not this latent, to the sampler's latent_image"}),
                "prompt": ("STRING", {"multiline": True, "default": ""}),
                "identity_strength": ("FLOAT", {"default": 1.0, "min": 0.0, "max": 1000.0, "step": 0.01, "round": 0.001,
                                                "tooltip": "fidelity to the identity image; 0 = described to the model, not shown"}),
                "scene_strength": ("FLOAT", {"default": 1.0, "min": 0.0, "max": 1000.0, "step": 0.01, "round": 0.001,
                                             "tooltip": "fidelity to the scene image; 0 = described to the model, not shown"}),
                "grounding_px": ("INT", {"default": 1024, "min": 0, "max": 4096, "step": 64,
                                         "tooltip": "size the text encoder sees of each image: at most the area of a square with this side; 0 = native"}),
            },
            "optional": optional,
        }

    RETURN_TYPES = ("MODEL", "CONDITIONING", "CONDITIONING", "MASK", "MASK", "MASK", "MASK", "MASK", "LATENT")
    RETURN_NAMES = ("model", "positive", "negative", "identity_mask", "reference_1_mask", "reference_2_mask",
                    "reference_3_mask", "reference_4_mask", "latent")
    OUTPUT_TOOLTIPS = ((None, None, None) + ("mask used: white is the area kept. All white = no mask, everything is kept",) * 5
                       + ("for the sampler's latent_image: the connected latent, or the image chosen under start_latent",))
    FUNCTION = "prep"
    CATEGORY = "krea2/gg"

    @classmethod
    def VALIDATE_INPUTS(cls, sam_checkpoint=SAM_CHECKPOINT):
        # Naming sam_checkpoint here skips ComfyUI's check that it is in the list. A saved workflow may name a file this
        # install lacks; it only matters with a keep text, and prep then uses another SAM 3 file or says what to download.
        return True

    DESCRIPTION = ("Prepares model and conditioning for KSampler from an identity image, a scene and up to four "
                   "references (outfits, objects, animals), each with an optional mask. Every image is optional.")

    def prep(self, model, clip, vae, latent, prompt, identity_strength, scene_strength, grounding_px,
             identity=None, identity_mask=None, identity_keep="", scene=None, scene_fit=SCENE_FITS[0],
             sam_checkpoint=SAM_CHECKPOINT, enable_node=True, rebalance=0.0, start_latent=START_LATENTS[0], **references):
        if not enable_node:
            identity, scene, references = None, None, {}
        start = {"scene": scene, "identity": identity, **references}.get(start_latent)
        if start is not None:
            latent = image_latent(start, vae, latent)
        if scene is not None and scene_fit == SCENE_FITS[0]:
            scene = crop_to_shape(scene, *latent["samples"].shape[-2:])
        used, sam = [torch.zeros(1, 64, 64)] * 5, []
        identity_mask = inverted(identity_mask, references.get("invert_identity_mask"))
        if identity is not None and painted(identity_mask):
            # A painted mask is used as painted, as on a reference; a keep word only finds the head to keep head and shoulders around.
            identity, used[0], _ = cut_out(identity, identity_mask)
        elif identity is not None:
            identity, used[0] = identity_crop(identity, keep_mask(identity, None, identity_keep, sam_checkpoint, sam))
        grounded = [image for image in (scene, identity) if image is not None]
        strengths = [1.0] * len(grounded)
        kept = [None] * len(grounded)
        for i in range(1, 5):
            reference, strength = references.get(f"reference_{i}"), references.get(f"reference_{i}_strength", 1.0)
            if reference is not None and strength > 0:
                reference, used[i], cells = cut_out(reference, keep_mask(reference, inverted(references.get(f"reference_{i}_mask"), references.get(f"invert_reference_{i}_mask")),
                                                                         references.get(f"reference_{i}_keep", ""), sam_checkpoint, sam))
                kept.append(cells)
                grounded.append(reference)
                strengths.append(strength)
        spans = [(start, end, strength) for (start, end), strength in zip(engine.grounding_spans(grounded, grounding_px), strengths)
                 if strength != 1.0]

        positive = scale_spans(engine.grounded_encode(clip, prompt, grounded, grounding_px), spans)
        # An empty prompt on the same images, the edit LoRAs' trained unconditional. A zeroed negative burns the
        # picture at CFG above 1; at CFG 1 the sampler never evaluates the negative.
        negative = scale_spans(engine.grounded_encode(clip, "", grounded, grounding_px), spans)
        positive, negative = engine.drop_masked(positive, grounded, kept, grounding_px), engine.drop_masked(negative, grounded, kept, grounding_px)
        if rebalance:
            positive, negative = rebalance_conditioning(positive, rebalance), rebalance_conditioning(negative, rebalance)

        # Scene first, aligned with the target; identity last, beside it. The engine's ref_boost and
        # ref_position apply to the last source, the _a ones to the first of two.
        sources = [(image, strength, position) for image, strength, position in
                   ((scene, scene_strength, POSITIONS[0]), (identity, identity_strength, POSITIONS[1]))
                   if image is not None and strength > 0]
        if not sources:
            return (model, positive, negative, *used, latent)
        (first, first_strength, first_position), (last, last_strength, last_position) = sources[0], sources[-1]
        model = engine.patch_model(model, vae, latent, first, last if len(sources) == 2 else None, "fit",
                                   last_strength, first_strength if len(sources) == 2 else 1.0, None,
                                   last_position, first_position)
        return (model, positive, negative, *used, latent)


HEAD_VIEWS = "head: front, three-quarter, side"
SHEET_VIEWS = ["portrait, front, side, back", "portrait, front, back", "portrait, front, side", HEAD_VIEWS]
SHEET_PANELS = {"portrait": "(far left): tight head-and-shoulders close-up of the {character}, the face filling the panel, cropped at the collarbones, not a full body.",
                "front": ": the same {character}, full body head to feet, front view, facing the camera.",
                "side": ": the same {character}, full body, strict side profile facing screen right.",
                "back": ": the same {character}, full body, back view, facing away from the camera."}
# Equal panels that fill the sheet: with a larger portrait or free widths the model adds another figure.
SHEET_PROMPT = """Character turnaround sheet in {shape}: {count} equal vertical panels in a single row, separated by thin light-gray gutters, all {count} panels on one shared plain neutral mid-gray studio background (about 18% gray), photorealistic, like a real film costume test shot in a studio.

{panels}
{bodies}: identical scale, feet on the same baseline, equal spacing, the same neutral standing pose with arms hanging relaxed, hands beside the thighs, feet hip-width apart. Calm neutral expression, lips closed, looking straight into the lens in panels 1 and 2."""


# Head and neck only, and nothing named that should stay out: "no shoulders, no hands" gave necks cut off in mid-air and kept no
# hands out. A steady turn (front, 45, 90 degrees) keeps the profile a profile and the three-quarter view facing the same way.
HEAD_PROMPT = """Head turnaround sheet in wide landscape format: three equal vertical panels in a single row, separated by thin light-gray gutters, all three panels on one shared plain neutral mid-gray studio background (about 18% gray), photorealistic, like a real film make-up test shot in a studio.

Panel 1 (far left): tight close-up of the head and neck of the {character}, front view, facing the camera, looking straight into the lens.
Panel 2: the same {character}, head and neck, three-quarter view, head turned 45 degrees toward screen right, both eyes visible.
Panel 3: the same {character}, head and neck, exact side profile seen from a camera at 90 degrees, the nose pointing at the right edge of the panel, the far eye and the far cheek hidden.
All three panels: identical scale, eyes on the same level, the head filling the panel, cropped at the base of the neck. Calm neutral expression, lips closed. Nothing but the head and neck is in the frame."""


def sheet_prompt(views, character, body, outfit, details, outfit_image=False):
    character = " ".join(character.split()) or "person"
    if views == HEAD_VIEWS:
        # Clothes and build below the neck widen the frame and bring in hands: only the details are added.
        prompt, body, outfit, outfit_image = HEAD_PROMPT.replace("{character}", character), "", "", False
    else:
        views = views.split(", ")
        panels = [f"Panel {i}" + (" " if view == "portrait" else "") + SHEET_PANELS[view].replace("{character}", character) for i, view in enumerate(views, 1)]
        shape, count, bodies = ("16:9 landscape", "four", "Panels 2 to 4") if len(views) == 4 else ("landscape format", "three", "Panels 2 and 3")
        prompt = SHEET_PROMPT.format(shape=shape, count=count, panels="\n".join(panels), bodies=bodies)
    if outfit_image:
        outfit = "the clothes shown in the second image" + (f"; {outfit.strip()}" if outfit.strip() else "")
    for label, text in ((f"Body of the {character}", body), ("Outfit, the same in every panel", outfit), ("Details", details)):
        if text.strip():
            prompt += f"\n\n{label}: {text.strip()}"
    return prompt


def sheet_size(views, megapixels, multiple):
    # The same sums as ComfyUI's Resolution Selector, with every panel 7:16 (head panels 4:5); four views at 1.75 give 1792 x 1024.
    ratio = (12, 5) if views == HEAD_VIEWS else (7 * len(views.split(", ")), 16)
    scale = math.sqrt(megapixels * 1024 * 1024 / (ratio[0] * ratio[1]))
    return tuple(max(1, round(side * scale / multiple)) * multiple for side in ratio)


def same_shape(images):
    # The frontend gives pictures of different shapes square cells, which fill half the node's picture strip:
    # the previews get one height and grey sides up to one width, at most 1024 pixels on the long side.
    if len(images) < 2:
        return images
    aspect = max(im.shape[2] / im.shape[1] for im in images)
    height = max(1, min(max(im.shape[1] for im in images), round(1024 / max(aspect, 1))))
    width = max(1, round(height * aspect))
    images = [comfy.utils.common_upscale(im.movedim(-1, 1), max(1, min(width, round(im.shape[2] * height / im.shape[1]))), height, "bilinear", "disabled").movedim(1, -1)
              for im in images]
    return [F.pad(im, (0, 0, (width - im.shape[2]) // 2, (width - im.shape[2] + 1) // 2), value=0.5) for im in images]


class Krea2CharacterSheet:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "model": ("MODEL", {"tooltip": "Krea 2 with the edit LoRAs applied"}),
                "clip": ("CLIP",),
                "vae": ("VAE",),
                "image": ("IMAGE", {"tooltip": "a photo of the character: calm expression, lips closed, neutral pose. The expression carries over to the sheet"}),
                "character": ("STRING", {"multiline": True, "default": "person", "placeholder": "woman, young Viking",
                                         "tooltip": "who it is, in a few words without a or the; repeated in the description of every panel"}),
                "body": ("STRING", {"multiline": True, "default": "", "placeholder": "build and height",
                                    "tooltip": "optional: build and height, e.g. heavyset with a big round belly, about 1.75 m tall. Wins over the build the photo suggests. "
                                               "Not used for head views"}),
                "outfit": ("STRING", {"multiline": True, "default": "", "placeholder": "every garment, down to the shoes",
                                      "tooltip": "every garment with its colour, down to the shoes, or what to add to the outfit picture. Clothes the photo shows stay on: "
                                                 "to change them, paint only the head in the mask. What nothing shows is invented, differently for each seed. "
                                                 "Not used for head views"}),
                "details": ("STRING", {"multiline": True, "default": "", "placeholder": "what the photo doesn't show",
                                       "tooltip": "optional: what the photo doesn't show, e.g. the back of the hair. For head views, only what is on the head"}),
                "views": (SHEET_VIEWS, {"default": SHEET_VIEWS[0],
                                        "tooltip": "the panels from left to right. With three, the full-body figures are about 15% larger; "
                                                   "the sheet gets the proportions that fit. head = three close-ups of the head and neck, "
                                                   "which leave out body, outfit and the outfit picture"}),
                "megapixels": ("FLOAT", {"default": 1.75, "min": 0.25, "max": 4.0, "step": 0.05, "round": 0.01,
                                         "tooltip": "size of the sheet. Recommended: up to 1.75. Larger sizes are used as set, but the number of panels gets unreliable; upscale the result instead"}),
                "multiple": ("INT", {"default": 16, "min": 8, "max": 128, "step": 8,
                                     "tooltip": "width and height are rounded to a multiple of this"}),
                "rebalance": ("FLOAT", {"default": 0.0, "min": 0.0, "max": 10.0, "step": 0.05,
                                        "tooltip": "0 = off. Otherwise Conditioning Krea2 Rebalance's default per-layer weights times "
                                                   "this, on positive and negative; about 0.7-0.8 with the V2 LoRAs, 1.0 with V1.2"}),
            },
            "optional": {
                "mask": ("MASK", {"tooltip": "the part of the photo to use: paint over the character, clothes included; everything else is hidden. "
                                             "Only the head = the clothes are left out too. Nothing painted = the whole photo"}),
                "outfit_image": ("IMAGE", {"tooltip": "optional: a picture of the clothes to wear, laid out, on a mannequin or worn by someone. "
                                                      "Paint only the head in the photo's mask, or the photo's clothes mix in. Not used for head views"}),
                "outfit_mask": ("MASK", {"tooltip": "the part of the outfit picture to use. When someone wears the clothes, paint over the clothes "
                                                    "only: unmasked, that person replaces the character in the full-body views"}),
                # web/invert.js shows these as a switch beside the mask's socket.
                "invert_mask": ("BOOLEAN", {"default": False, "tooltip": "use what is outside the mask instead"}),
                "invert_outfit_mask": ("BOOLEAN", {"default": False, "tooltip": "use what is outside the mask instead"}),
            },
        }

    RETURN_TYPES = ("MODEL", "CONDITIONING", "CONDITIONING", "LATENT")
    RETURN_NAMES = ("model", "positive", "negative", "latent")
    OUTPUT_TOOLTIPS = (None, None, None, "an empty latent of the sheet's size, for the sampler's latent_image")
    FUNCTION = "prep"
    CATEGORY = "krea2/gg"
    DESCRIPTION = ("Prepares model, conditioning and latent for KSampler to make a character sheet from one photo: "
                   "a portrait and full-body views (front, side, back) in one picture.")

    def prep(self, model, clip, vae, image, character, body, outfit, details, views, megapixels, multiple, rebalance,
             mask=None, outfit_image=None, outfit_mask=None, invert_mask=False, invert_outfit_mask=False):
        mask, outfit_mask = inverted(mask, invert_mask), inverted(outfit_mask, invert_outfit_mask)
        latent = nodes.EmptyLatentImage().generate(*sheet_size(views, megapixels, multiple))[0]
        photo, image = image, cut_out(image, mask)[0]
        grounded, kept = [image], [None]
        if views == HEAD_VIEWS:
            outfit_image = None
        if outfit_image is not None:
            outfit_cut, _, cells = cut_out(outfit_image, outfit_mask)
            grounded.append(outfit_cut)
            kept.append(cells)
        positive = engine.grounded_encode(clip, sheet_prompt(views, character, body, outfit, details, outfit_image is not None), grounded, 1024)
        negative = engine.grounded_encode(clip, "", grounded, 1024)
        positive, negative = engine.drop_masked(positive, grounded, kept, 1024), engine.drop_masked(negative, grounded, kept, 1024)
        if rebalance:
            positive, negative = rebalance_conditioning(positive, rebalance), rebalance_conditioning(negative, rebalance)
        # Aligned: a photo beside the sheet acts as one more panel, pushes the back view off the edge and bleeds in there.
        model = engine.patch_model(model, vae, latent, image, None, "fit", 1.0, 1.0, None, POSITIONS[0], POSITIONS[0])
        # The node shows the cut-outs of painted masks; an empty list clears those from an earlier run.
        cut = [im for im, original in ((image, photo), (grounded[-1], outfit_image)) if original is not None and im is not original]
        preview = {"images": [shown for im in same_shape(cut) for shown in nodes.PreviewImage().save_images(im)["ui"]["images"]]}
        return {"ui": preview, "result": (model, positive, negative, latent)}


def resize(image, mask, size):
    if size == tuple(image.shape[1:3]):
        return image, mask
    return (comfy.utils.common_upscale(image.movedim(-1, 1), size[1], size[0], "lanczos", "disabled").movedim(1, -1),
            F.interpolate(mask[:, None], size=size, mode="bilinear")[:, 0])


def stitch(cuts, direction):
    # Images with their masks, each resized to the height (right) or width (down) of the first.
    height, width = cuts[0][0].shape[1:3]
    images, masks = [], []
    for image, mask in cuts:
        h, w = image.shape[1:3]
        image, mask = resize(image, mask, (height, max(1, round(w * height / h))) if direction == "right" else (max(1, round(h * width / w)), width))
        images.append(image)
        masks.append(mask)
    dim = 2 if direction == "right" else 1
    return torch.cat(images, dim), torch.cat(masks, dim)


class StitchImagesMasks(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="GGStitchImagesMasks",
            display_name="Stitch Images and Masks (gg)",
            category="krea2/gg",
            is_output_node=True,
            description="Puts images side by side, one under the other or in a grid. An image with a painted mask is cut out first: the masked area on grey, cropped to it.",
            inputs=[
                io.Combo.Input("direction", options=["right", "down", "grid"], default="grid", tooltip="Where each next image goes. Images, or their cut-outs, are resized to the height (right) or width (down) of the first. grid makes rows of equal width: two images a row for up to four, three for up to nine, and so on."),
                io.Image.Input("image_1"),
                # web/stitch.js shows the pairs in use and one free pair; web/invert.js shows invert_mask_N as a switch beside mask_N.
                *(socket for n in range(1, STITCH_PAIRS + 1) for socket in (
                    *([io.Image.Input(f"image_{n}", optional=True)] if n > 1 else []),
                    io.Mask.Input(f"mask_{n}", optional=True, tooltip=f"Belongs to image_{n}. Painted, it cuts the image out; empty or not connected, the whole image is used."),
                    io.Boolean.Input(f"invert_mask_{n}", default=False, optional=True, tooltip=f"Use what is outside mask_{n} instead."))),
            ],
            outputs=[io.Image.Output(display_name="image"), io.Mask.Output(display_name="mask", tooltip="The area each image fills in the stitched picture: white for whole images, the cropped mask for cut-outs.")],
        )

    @classmethod
    def execute(cls, direction, **sockets) -> io.NodeOutput:
        cuts = []
        for n in sorted(int(name.removeprefix("image_")) for name, value in sockets.items() if name.startswith("image_") and value is not None):
            image = sockets[f"image_{n}"][..., :3]
            used = torch.ones(image.shape[:3], device=image.device)
            box = mask_box(image, inverted(sockets.get(f"mask_{n}"), sockets.get(f"invert_mask_{n}")))
            if box is not None:
                # As cut_out: the masked area on grey, cropped to it.
                used, y0, y1, x0, x1 = box
                used = used.to(image)
                image = torch.lerp(torch.full_like(image, 0.5), image, used[..., None])[:, y0:y1, x0:x1]
                used = used[:, y0:y1, x0:x1]
            cuts.append((image, used))
        batch = max(image.shape[0] for image, _ in cuts)
        cuts = [(comfy.utils.repeat_to_batch_size(image, batch), comfy.utils.repeat_to_batch_size(used, batch)) for image, used in cuts]
        if direction != "grid":
            image, mask = stitch(cuts, direction)
        else:
            columns = math.ceil(math.sqrt(len(cuts)))
            rows = [stitch(cuts[i:i + columns], "right") for i in range(0, len(cuts), columns)]
            if len(rows) > 1 and len(cuts) % columns:
                # A last row with fewer images keeps the scale of a full row at most, with grey to its right.
                (image, mask), (height, width) = rows[-1], rows[0][0].shape[1:3]
                scale = min(height / image.shape[1], width / image.shape[2])
                image, mask = resize(image, mask, (max(1, round(image.shape[1] * scale)), min(width, max(1, round(image.shape[2] * scale)))))
                rows[-1] = (F.pad(image, (0, 0, 0, width - image.shape[2]), value=0.5), F.pad(mask, (0, width - mask.shape[2])))
            image, mask = stitch(rows, "down")
        return io.NodeOutput(image, mask, ui=ui.PreviewImage(image, cls=cls))


NODE_CLASS_MAPPINGS = {"Krea2EditPrep": Krea2EditPrep, "Krea2Compose": Krea2Compose, "Krea2CharacterSheet": Krea2CharacterSheet,
                       "GGStitchImagesMasks": StitchImagesMasks}
NODE_DISPLAY_NAME_MAPPINGS = {"Krea2EditPrep": "Krea2 Edit Prep (gg)", "Krea2Compose": "Krea2 Compose (gg)",
                              "Krea2CharacterSheet": "Krea2 Character Sheet (gg)", "GGStitchImagesMasks": "Stitch Images and Masks (gg)"}
# web/docs/<node id>.md is the node help page in the ComfyUI frontend.
WEB_DIRECTORY = "./web"
