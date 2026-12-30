"""In-context edit engine for Krea 2: grounded encode and source patch.

Derived from comfyui-krea2edit by lbouaraba (https://github.com/lbouaraba/comfyui-krea2edit),
commit 13ef60f (v2.0.0), Apache-2.0 (LICENSES/Apache-2.0.txt). Its forward is ComfyUI's
SingleStreamDiT._forward (GPL-3.0) with source tokens prepended.

Modified for GG Krea2: the node classes became the functions patch_model and grounded_encode,
and code that Krea2 Edit Prep's call can't reach was removed (the latent source path, the
latent-only and missing-target_latent branches, the system prompt override, debug prints).
The target is padded circular instead of replicate (krea2edit#35). Everything else keeps
upstream's names and math, so upstream fixes can be diffed in.

ComfyUI's native Krea2 `_forward` is text-to-image only: it builds the sequence
`[text | target]`. The edit LoRAs (trained in ai-toolkit) need the *appearance path*:
the VAE-encoded SOURCE latent prepended as a block of clean tokens, distinguished from
the (noisy) target purely by the 3-axis RoPE frame index (source=1, target=0, h/w
aligned). patch_model adds that by wrapping the model's DIFFUSION_MODEL forward and
rebuilding the sequence as `[text | source(frame=1) | target(frame=0)]`, keeping only
the target tokens out, using the model's own submodules.
"""
import logging
import math

import torch
import torch.nn.functional as F
from einops import rearrange

import comfy.patcher_extension
import comfy.utils
import comfy.ldm.common_dit
from comfy.ldm.flux.layers import timestep_embedding


def _imgids(bs, frame, h_, w_, device):
    ids = torch.zeros(h_, w_, 3, device=device, dtype=torch.float32)
    ids[..., 0] = frame
    ids[..., 1] = torch.arange(h_, device=device, dtype=torch.float32)[:, None]
    ids[..., 2] = torch.arange(w_, device=device, dtype=torch.float32)[None, :]
    return ids.reshape(1, h_ * w_, 3).repeat(bs, 1, 1)


def _imgids_offset(bs, frame, gh, gw, th, tw, device):
    """Stride-1 integer positions at a centered integer offset. For `fit` refs the
    pixels are already resampled to target grid density, so the position grid is
    stride-1 BY CONSTRUCTION — scaling it again only manufactures skip/collision
    artifacts. Requires gh<=th, gw<=tw (guaranteed by the floor+cap in fit)."""
    # fractional center (2026-07-28): integer floor placed odd-gap refs 8px off
    # their true center — RoPE is continuous, half-token positions are exact.
    off_h, off_w = max(0.0, (th - gh) / 2), max(0.0, (tw - gw) / 2)
    ids = torch.zeros(gh, gw, 3, device=device, dtype=torch.float32)
    ids[..., 0] = frame
    ids[..., 1] = (torch.arange(gh, device=device, dtype=torch.float32) + off_h)[:, None]
    ids[..., 2] = (torch.arange(gw, device=device, dtype=torch.float32) + off_w)[None, :]
    return ids.reshape(1, gh * gw, 3).repeat(bs, 1, 1)


def _place_refs(ref_ids, modes, h_, w_):
    """Reference placement on the h/w RoPE axes (frame axis untouched: refs keep 1..N).
    aligned (trained): ref token (h, w) sits on target token (h, w) -- how the models were trained.
    beside: each ref is shifted to the right of the target canvas (and of earlier refs): no h/w overlap,
            vertical placement and the ref's internal layout unchanged.
    bag of features (experimental): every token of a ref gets one position (the target's centre), so
            attention to it is decided by content alone; the ref's layout is discarded.
    modes: one per ref (a single string applies to all), e.g. scene aligned + subject beside."""
    if isinstance(modes, str):
        modes = [modes] * len(ref_ids)
    out, x0 = [], float(w_)
    for ids, mode in zip(ref_ids, modes):
        if mode.startswith("aligned"):
            out.append(ids)
            continue
        ids = ids.clone()
        if mode.startswith("beside"):
            ids[..., 2] = ids[..., 2] - ids[..., 2].min() + x0
            x0 = float(ids[..., 2].max()) + 1.0
        elif mode.startswith("bag"):
            ids[..., 1] = (h_ - 1) / 2.0
            ids[..., 2] = (w_ - 1) / 2.0
        else:
            raise ValueError(f"unknown ref_position {mode!r}")
        out.append(ids)
    return out


def _to_4d(v):
    """(B,C,T,H,W) -> (B*T,C,H,W); pass 4D through. Images use T=1."""
    if v.ndim == 5:
        b, c, t, h, w = v.shape
        return v.reshape(b * t, c, h, w)
    return v


def _fit_src(src, H, W):
    """Fit a source latent to the target grid the way TRAINING did: center-crop to
    the target aspect ratio, then resize. A plain interpolate (the pre-fix behavior)
    STRETCHES mixed-AR sources — users saw stretched people whenever their input AR
    differed from the output resolution."""
    sh, sw = src.shape[-2:]
    if (sh, sw) == (H, W):
        return src
    s = max(H / sh, W / sw)
    ch, cw = min(sh, int(round(H / s))), min(sw, int(round(W / s)))
    y0, x0 = (sh - ch) // 2, (sw - cw) // 2
    src = src[..., y0:y0 + ch, x0:x0 + cw]
    return F.interpolate(src.float(), size=(H, W), mode="bilinear")


def _fit_encode_image(image, vae, H, W, cache, key, fit_mode="crop"):
    """Pixel-space source prep (blur-proof path): center-crop the IMAGE to the
    target AR, resize to the exact target pixel grid, VAE-encode. Latent-space
    resizing (the old fallback) softens VAE latents — this path never resizes
    latents at all. Cached per target resolution (encode once, not per step)."""
    key = key + (fit_mode,)
    if key in cache:
        return cache[key]
    px_h, px_w = H * 8, W * 8
    img = image.movedim(-1, 1)  # B,H,W,C -> B,C,H,W
    ih, iw = img.shape[-2:]
    if fit_mode == "fit":
        # "bilinear" answer to scale mismatch: resample CONTENT (pixel space, bicubic)
        # to the target's grid density instead of moving positions. AR-preserving
        # fit-inside, no crop, no grey canvas — the forward places it at an integer
        # centered offset (scaled-pos with s=1 -> stride 1, no rounding artifacts).
        sc = min(px_h / ih, px_w / iw)
        # NEAR-MATCHED AR: fill the target grid EXACTLY via a minimal center-crop.
        # Fit-inside margins of 1-2 tokens are not harmless: target edge columns
        # with no ref correspondence get filled by repeating adjacent ref content
        # (2026-07-14 edge-duplication bug: ref (74,54) vs target (74,56)).
        # This also restores the design promise fit == crop at matched AR.
        CROP_TOL = 0.08
        if ih * sc >= px_h * (1 - CROP_TOL) and iw * sc >= px_w * (1 - CROP_TOL):
            s = max(px_h / ih, px_w / iw)
            ch, cw = min(ih, int(round(px_h / s))), min(iw, int(round(px_w / s)))
            y0, x0 = (ih - ch) // 2, (iw - cw) // 2
            img = img[..., y0:y0 + ch, x0:x0 + cw]
            nh, nw = px_h, px_w
        else:
            # genuine AR mismatch: MUST match the trainer's _fit_prep EXACTLY
            # (krea2_edit.py) — /16 floor snap capped at the target's /16 floor.
            # The model is trained on this geometry; a /8-round node grid would
            # produce a different ref latent size -> different centered offset ->
            # a visible margin-boundary seam even from a well-trained model
            # (train/infer geometry must be byte-identical). 2026-07-15 alignment.
            nh = min(max(16, int(ih * sc) // 16 * 16), max(16, px_h // 16 * 16))
            nw = min(max(16, int(iw * sc) // 16 * 16), max(16, px_w // 16 * 16))
            # CROP-TO-GRID (2026-07-28 seam-doubling RCA): resizing ih*sc -> floor16
            # SQUASHES content by up to 15px; the misregistration peaks exactly at
            # the ref band edges — the outpaint seam — and renders as a doubled
            # band (proven causal: 754px vs 753px input A/B, one pixel flips
            # clean<->worst). Center-crop the source so the fitted axis lands on
            # the /16 grid at scale sc EXACTLY: zero squash, stride-1 stays true.
            ch2, cw2 = min(ih, max(1, int(round(nh / sc)))), min(iw, max(1, int(round(nw / sc))))
            y0, x0 = (ih - ch2) // 2, (iw - cw2) // 2
            img = img[..., y0:y0 + ch2, x0:x0 + cw2]
        img = F.interpolate(img.float(), size=(nh, nw), mode="bicubic", antialias=True)
        lat = vae.encode(img.movedim(1, -1)[..., :3].clamp(0, 1))
        cache[key] = lat
        return lat
    # crop (default / "v1 legacy"): center-crop to the target AR, then resize.
    s = max(px_h / ih, px_w / iw)
    ch, cw = min(ih, int(round(px_h / s))), min(iw, int(round(px_w / s)))
    y0, x0 = (ih - ch) // 2, (iw - cw) // 2
    img = img[..., y0:y0 + ch, x0:x0 + cw]
    img = F.interpolate(img.float(), size=(px_h, px_w), mode="bicubic", antialias=True)
    lat = vae.encode(img.movedim(1, -1)[..., :3].clamp(0, 1))
    cache[key] = lat
    return lat


def _ref_attn_bias(boosts, boost_mask, txtlen, slens, tgtlen, mask_hw, device, dtype):
    """Additive attention-logit bias on the [text | refs... | target] sequence.

    boosts: per-ref factor on target->ref attention, aligned with the source blocks
    (last entry = last ref = the subject by workflow convention). Equivalent to
    multiplying those keys' post-softmax attention weight before renormalization.
    boost_mask (ComfyUI MASK, ref-image pixel space) restricts the LAST ref's boost
    to a region (e.g. the face).
    """
    nsrc = len(slens)
    offs = [txtlen]
    for sl in slens:
        offs.append(offs[-1] + sl)
    rows0 = offs[-1]
    L = rows0 + tgtlen
    bias = torch.zeros(1, 1, L, L, device=device, dtype=dtype)
    for i, b in enumerate(boosts):
        if b == 1.0:
            continue
        off, sl = offs[i], slens[i]
        if boost_mask is not None and i == nsrc - 1 and mask_hw is not None:
            mask = boost_mask[:1]
            if mask.ndim == 2:
                mask = mask[None]
            mask = F.interpolate(mask[None].float(), size=mask_hw[i], mode="area")[0, 0]
            cols = off + torch.nonzero(mask.reshape(-1) > 0.5, as_tuple=True)[0].to(device)
        else:
            cols = torch.arange(off, off + sl, device=device)
        bias[:, :, rows0:, cols] = math.log(max(b, 1e-4))
    return bias


def krea2_edit_forward(m, x, timesteps, context, src_latent, transformer_options,
                       ref_boost=1.0, ref_boost_a=1.0, ref_boost_mask=None,
                       ref_native=False, pos_mode="anchor", ref_position="aligned (trained)",
                       ref_position_a="aligned (trained)"):
    """Krea2 SingleStreamDiT._forward, but with source block(s) prepended.

    m           : the SingleStreamDiT (LoRA-patched at sample time)
    x           : (B,C,H,W) or (B,C,T,H,W) noisy TARGET latent
    src_latent  : clean SOURCE latent (VAE-encoded), 4D/5D — or a LIST of them
                  (multi-ref: [scene, subject], frames 1..N, training-matched)
    context     : (B, seq, txtlayers*txtdim) — the 12-layer Qwen3-VL stack
    """
    patch = m.patch

    # Mirror ComfyUI _forward: latents may arrive 5D (B,C,T,H,W) for this model.
    temporal = x.ndim == 5
    if temporal:
        b5, c5, t5, h5, w5 = x.shape
    x = _to_4d(x)
    bs, c, H_orig, W_orig = x.shape

    # Circular like ComfyUI's native forward: upstream's replicate padding streaks the last 8px
    # of sizes that aren't a multiple of 16 (krea2edit#35).
    x = comfy.ldm.common_dit.pad_to_patch_size(x, (patch, patch))
    H, W = x.shape[-2], x.shape[-1]
    h_, w_ = H // patch, W // patch

    # source(s) -> (bs, C, H, W): flatten temporal, match batch, fit to the target grid
    # (center-crop to target AR then resize — training-matched; never stretch).
    src_list = src_latent if isinstance(src_latent, (list, tuple)) else [src_latent]
    srcs = []
    for sl in src_list:
        src = _to_4d(sl).to(x.device, x.dtype)
        if src.shape[0] != bs:
            src = src[:1].expand(bs, *src.shape[1:])
        if not ref_native and src.shape[-2:] != (H, W):
            src = _fit_src(src, H, W).to(x.dtype)
        srcs.append(comfy.ldm.common_dit.pad_to_patch_size(src, (patch, patch), padding_mode="replicate"))
    src_grids = [(s_.shape[-2] // patch, s_.shape[-1] // patch) for s_ in srcs]

    context = m._unpack_context(context)                       # (B, seq, 12, 2560)

    tgt_img = m.first(rearrange(x, "b c (h ph) (w pw) -> b (h w) (c ph pw)", ph=patch, pw=patch))
    src_imgs = [m.first(rearrange(s_, "b c (h ph) (w pw) -> b (h w) (c ph pw)", ph=patch, pw=patch))
                for s_ in srcs]

    t = m.tmlp(timestep_embedding(timesteps, m.tdim).unsqueeze(1).to(tgt_img.dtype))
    tvec = m.tproj(t)

    context = m.txtfusion(context, mask=None, transformer_options=transformer_options)
    context = m.txtmlp(context)

    txtlen, tgtlen = context.shape[1], tgt_img.shape[1]
    srclen = sum(si.shape[1] for si in src_imgs)
    combined = torch.cat([context] + src_imgs + [tgt_img], dim=1)  # [text | refs... | target]

    device = combined.device
    if pos_mode == "stride1" and ref_native:
        ref_ids = [_imgids_offset(bs, i + 1, gh, gw, h_, w_, device)
                   for i, (gh, gw) in enumerate(src_grids)]
    else:
        ref_ids = [_imgids(bs, i + 1, gh, gw, device) for i, (gh, gw) in enumerate(src_grids)]
    # per-ref placement, same convention as ref_boost/ref_boost_a: last ref = subject (ref_position),
    # earlier refs = scene (ref_position_a)
    ref_ids = _place_refs(ref_ids, [ref_position_a] * (len(ref_ids) - 1) + [ref_position], h_, w_)
    pos = torch.cat([
        torch.zeros(bs, txtlen, 3, device=device, dtype=torch.float32)]   # text @ 0
        + ref_ids
        + [_imgids(bs, 0, h_, w_, device)],                                    # target frame=0
        dim=1)
    freqs = m.pe_embedder(pos)

    attn_bias = None
    if ref_boost != 1.0 or ref_boost_a != 1.0:
        # last ref = subject (single-ref: the only ref); earlier refs (scene) get ref_boost_a
        boosts = [ref_boost_a] * (len(src_imgs) - 1) + [ref_boost]
        attn_bias = _ref_attn_bias(boosts, ref_boost_mask, txtlen,
                                   [si.shape[1] for si in src_imgs], tgtlen,
                                   src_grids, combined.device, combined.dtype)

    for block in m.blocks:
        combined = block(combined, tvec, freqs, attn_bias, transformer_options=transformer_options)

    final = m.last(combined, t)
    out = final[:, txtlen + srclen: txtlen + srclen + tgtlen, :]         # target tokens only
    out = rearrange(out, "b (h w) (c ph pw) -> b c (h ph) (w pw)",
                    h=h_, w=w_, ph=patch, pw=patch, c=m.channels)
    out = out[:, :, :H_orig, :W_orig]
    if temporal:
        out = out.reshape(b5, t5, m.channels, H_orig, W_orig).movedim(1, 2)
    return out


def patch_model(model, vae, target_latent, source_image, source_image_b, fit_mode,
                ref_boost, ref_boost_a, ref_boost_mask, ref_position, ref_position_a):
    """Clone of model whose forward attends to the reference image(s); upstream's Krea2EditModelPatch.patch."""
    m = model.clone()
    px_cache = {}   # pixel-path encoded sources, keyed per target resolution
    mm = model.model  # for process_latent_in on the pixel path
    state = {"announced": False}

    # Pre-encode OUTSIDE the sampling window. vae.encode -> load_models_gpu ->
    # free_memory(keep_loaded=[]), which partially unloads whatever is resident —
    # including the diffusion model, if the first call lands inside the sampler.
    # Nothing re-expands it (sampler_helpers loads once, before the loop), so the
    # rest of the run streams weights from CPU every step. Running the encode here,
    # at node-execution time, restores the ordinary VAEEncode -> KSampler order
    # where the sampler evicts the VAE instead of the reverse.
    Hh, Ww = target_latent["samples"].shape[-2], target_latent["samples"].shape[-1]
    _fit_encode_image(source_image, vae, Hh, Ww, px_cache, ("a", Hh, Ww), fit_mode)
    if source_image_b is not None:
        _fit_encode_image(source_image_b, vae, Hh, Ww, px_cache, ("b", Hh, Ww), fit_mode)
    primed = (Hh, Ww)

    def wrapper(executor, x, timesteps, context, *wargs, **kwargs):
        # ComfyUI signature drift (2026-07-19, commit c9602625 adds ref_latents):
        #   old: execute(x, t, ctx, attention_mask, transformer_options)
        #   new: execute(x, t, ctx, attention_mask, ref_latents, transformer_options)
        # Accept both: transformer_options is the trailing dict; any native
        # ref_latents are ignored (this patch supplies its own source path).
        transformer_options = kwargs.pop("transformer_options", None)
        if transformer_options is None:
            transformer_options = {}
            for a in reversed(wargs):
                if isinstance(a, dict):
                    transformer_options = a
                    break
        dm = executor.class_obj  # the SingleStreamDiT instance
        xx = _to_4d(x)
        Hh, Ww = xx.shape[-2], xx.shape[-1]
        if not state["announced"]:
            state["announced"] = True
            if primed != (Hh, Ww):
                logging.warning(f"Krea2 Edit Prep: its latent is {primed[0] * 8}x{primed[1] * 8}px but sampling is at "
                                f"{Hh * 8}x{Ww * 8}px, so the images are encoded mid-sampling. Feed the sampler the same latent.")
        lat = mm.process_latent_in(_fit_encode_image(source_image, vae, Hh, Ww, px_cache, ("a", Hh, Ww), fit_mode))
        if source_image_b is not None:
            lat = [lat, mm.process_latent_in(_fit_encode_image(source_image_b, vae, Hh, Ww, px_cache, ("b", Hh, Ww), fit_mode))]
        return krea2_edit_forward(dm, x, timesteps, context, lat, transformer_options,
                                  ref_boost=ref_boost, ref_boost_a=ref_boost_a,
                                  ref_boost_mask=ref_boost_mask,
                                  ref_native=(fit_mode == "fit"),
                                  pos_mode=("stride1" if fit_mode == "fit" else "anchor"),
                                  ref_position=ref_position, ref_position_a=ref_position_a)

    to = m.model_options.setdefault("transformer_options", {})
    comfy.patcher_extension.add_wrapper_with_key(
        comfy.patcher_extension.WrappersMP.DIFFUSION_MODEL, "krea2_edit", wrapper, to
    )
    return m


# Image-grounded instruction encode, the semantic path of the edit LoRAs. Training always
# encodes the instruction together with the source image(s) through Qwen3-VL (user turn =
# <vision tokens> + instruction) and taps 12 layers; stock CLIPTextEncode is text-only.
# Needs a qwen3vl text encoder with the vision tower. grounding_px caps the area fed to the VLM
# at that of a grounding_px square, 0 = native resolution. For CFG, ground the negative too: empty prompt, same images.
GROUNDING_SYSTEM = ("Describe the image by detailing the color, shape, size, "
                    "texture, quantity, text, spatial relationships of the objects and background:")


def _grounding_size(h, w, grounding_px):
    # A cap on the long side left wide and tall pictures, such as stitched outfit photos, too few pixels for small details.
    if grounding_px and h * w > grounding_px ** 2:
        s = grounding_px / math.sqrt(h * w)
        return round(h * s), round(w * s)
    return h, w


def _prep(image, grounding_px):
    samples = image.movedim(-1, 1)  # B,H,W,C -> B,C,H,W
    h, w = _grounding_size(samples.shape[2], samples.shape[3], grounding_px)
    if (h, w) != tuple(samples.shape[2:]):
        samples = comfy.utils.common_upscale(samples, w, h, "area", "disabled")
    return samples.movedim(1, -1)[:, :, :, :3]


def _grounding_grid(image, grounding_px):
    # Rows and columns of an image's tokens; follows comfy.text_encoders.qwen_vl.process_qwen2vl_images (patch 16, merge 2).
    h, w = _grounding_size(image.shape[1], image.shape[2], grounding_px)
    h_bar, w_bar = round(h / 32) * 32, round(w / 32) * 32
    if h_bar * w_bar > 12845056:
        beta = math.sqrt(h * w / 12845056)
        h_bar, w_bar = max(32, math.floor(h / beta / 32) * 32), max(32, math.floor(w / beta / 32) * 32)
    elif h_bar * w_bar < 3136:
        beta = math.sqrt(3136 / (h * w))
        h_bar, w_bar = math.ceil(h * beta / 32) * 32, math.ceil(w * beta / 32) * 32
    return h_bar // 32, w_bar // 32


def grounding_spans(images, grounding_px):
    """(start, end) of each image's tokens in grounded_encode's conditioning, which starts at the first
    <|vision_start|>."""
    spans, pos = [], 0
    for image in images:
        rows, columns = _grounding_grid(image, grounding_px)
        spans.append((pos + 1, pos + 1 + rows * columns))
        pos += rows * columns + 2
    return spans


def drop_masked(conditioning, images, kept, grounding_px):
    """Removes the tokens of the cells a mask leaves little of. The model copies a fill it is shown, as a grey shape
    or a grey face, so it is not shown the fill. kept: per image the mask of what is kept, of the image's size, or
    None for all of it."""
    if all(mask is None for mask in kept):
        return conditioning
    tokens = torch.ones(conditioning[0][0].shape[1], dtype=torch.bool)
    for image, mask, (start, end) in zip(images, kept, grounding_spans(images, grounding_px)):
        if mask is not None:
            # The text encoder reads the first image of a batch only.
            cells = F.adaptive_avg_pool2d(mask[None, :1].float(), _grounding_grid(image, grounding_px)).flatten()
            # Half of the fullest cell, not of a whole one: a thin strap fills no cell by half and would lose every token.
            tokens[start:end] = (cells > cells.max() / 2).cpu()
    return [[cond[:, tokens.to(cond.device)], extras] for cond, extras in conditioning]


def grounded_encode(clip, prompt, images, grounding_px):
    if not images:  # text-only fallback = old behavior
        tokens = clip.tokenize(prompt)
        return clip.encode_from_tokens_scheduled(tokens)
    imgs = [_prep(image, grounding_px) for image in images]
    template = ("<|im_start|>system\n" + GROUNDING_SYSTEM + "<|im_end|>\n<|im_start|>user\n"
                + "<|vision_start|><|image_pad|><|vision_end|>" * len(imgs) + "{}<|im_end|>\n<|im_start|>assistant\n")
    tokens = clip.tokenize(prompt, images=imgs, llama_template=template)
    return clip.encode_from_tokens_scheduled(tokens)
