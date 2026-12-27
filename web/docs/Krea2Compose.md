# Krea2 Compose (gg)

Turns an identity image, a scene and up to four references into `model`, `positive` and `negative` for a KSampler. Every image is optional. Connect an Empty Latent of the size you want to `latent`, and this node's `latent` output to the KSampler's `latent_image`. Apply the edit LoRAs before this node.

**Needs the Krea 2 edit LoRAs**, loaded before this node: [Identity Edit V2](https://huggingface.co/conradlocke/krea2-identity-edit/blob/main/krea2_identity_edit_v2.safetensors) and [General Edit V2](https://huggingface.co/conradlocke/krea2-identity-edit/blob/main/krea2_general_edit_v2.safetensors) at about 0.5 each, or [Identity Edit V1.2](https://huggingface.co/conradlocke/krea2-identity-edit/blob/main/krea2_identity_edit_v1_2.safetensors) at 1.0. Without them only the prompt works properly: reference images come out pasted in, distorted or missing.

## Inputs

| Input | Use it for | What happens |
| --- | --- | --- |
| `scene` | the place | described and shown aligned with the picture, so its layout is kept |
| `identity` | the person to keep | described to the model and shown beside the picture, so the likeness is kept and the pose is free |
| `reference_1` to `reference_4` | outfits, objects, animals | described only; their layout is free |

## Naming images in the prompt

"The first image", "the second image" count the connected images in this order: scene, identity, then the references by number. An image that isn't connected, or a reference at strength 0, is not counted.

## Mask outputs

The green output on the identity row and on each reference row is the mask used for that image (the scene row has none): white is the area kept, and all white means no mask (everything is kept). For the identity with a keep word it is the head-and-shoulders box. Connect a Preview Mask to check.

## Masks

Any node that outputs a mask works: a painted mask, Mask by Touch, or the keep fields below.

- `identity_mask`: only the masked part is used; the rest is hidden. Paint the head with its hair and the shoulders: the face alone gives a weaker likeness. Leave unpainted what the prompt should replace, such as eye make-up; unpainted hair comes out bald unless the prompt describes hair. Name a background in the prompt, or the grey around the masked identity can become the backdrop. Paint the person, not the background: with the background painted the model tends to copy the photo as it is, grey holes included. With `identity_keep` instead, the node keeps the head and shoulders around what SAM finds; on a character sheet `head` picks the portrait. A head sheet from Krea2 Character Sheet can be connected as it is; if it shows clothes, paint the heads.
- `reference_N_mask`: only the masked part is used; the rest is hidden. Mask the clothes when someone else wears them, or that person replaces the identity.
- An empty mask means the whole image. A picture with transparency is the exception: Load Image makes the transparent area its mask, so that area would be what is kept.
- A connected mask has a small **invert** switch beside its socket. Click it and it reads *inverted*: the part outside the mask is used instead. Use it for a picture with transparency, where Load Image masks the transparent area.

## Keep fields (SAM 3)

Instead of wiring a mask, type what to keep: `dog`, `head`, or several things like `jacket, jeans, boots`. The node finds them with the SAM 3 checkpoint chosen under **sam_checkpoint**; put `sam3.1_multiplex_fp16.safetensors` (from [Comfy-Org/sam3.1](https://huggingface.co/Comfy-Org/sam3.1), folder `checkpoints`) in `ComfyUI/models/checkpoints` and restart ComfyUI (0.20 or newer). Without one, the node says so under its rows and the keep fields are dimmed; everything else works. A workflow that names a SAM file you don't have uses the SAM 3 file you do have. SAM takes the best match for each name; `face:4` takes up to four. A painted mask wins over the text. If SAM finds nothing, the whole image is used and the console says so. The checkpoint is only loaded when a keep field is filled in.

## Controls

- **strength** (the number on each row): drag left or right to change it, double-click to type.
- **scene and identity strength**: 1.0 neutral, above 1 copies the image more closely, 0 describes the image without showing it.
- **reference strength**: below 1 the reference is followed more loosely (at 0.25 a dog keeps its kind but loses its markings and bandana); above about 2 nothing more changes; 0 leaves the reference out.
- **scene_fit**: *crop to fill* crops the scene to the picture's shape so it covers the whole picture. *fit inside* keeps the whole scene; where it doesn't reach, the model invents the rest, often from the references.
- **grounding_px**: the size the text encoder sees of each image: at most the area of a square with this side, so a wide or tall image keeps as many pixels as a square one.
- **rebalance**: 0 is off. Any other value applies Conditioning Krea2 Rebalance's default per-layer weights times that value to `positive` and `negative`; about 0.7 to 0.8 with the V2 LoRAs, 1.0 with V1.2.
- **start_latent**: what the `latent` output holds. *input latent* passes on whatever is connected to the `latent` input, usually an empty latent. Choosing an image crops it to that latent's size and encodes it, so sampling starts from the image and keeps its framing; lower the sampler's denoise for that (for example 0.75). The image is used as connected, before any mask or keep text. If the chosen image isn't connected, the input latent is passed on.
- **enable_node**: disabled turns the node into plain text-to-image without rewiring: the images are ignored, the model passes through unchanged and the prompt is encoded as text only. It takes a wire, so one boolean can switch a whole workflow.

The `negative` output is an empty prompt on the same images. It works at any CFG, so Krea 2 Raw at CFG 3 to 4 needs no extra node; at CFG 1 (Turbo) the sampler ignores it.

## Edit LoRAs

Identity Edit V2 + General Edit V2 at about 0.5 to 0.6 each keep a likeness best. Identity Edit V1.2 at 1.0 works, with a weaker likeness.

Full guide with examples: [Krea2 Compose guide](https://github.com/xducer/comfyui-gg-krea2/blob/main/docs/compose.md)
