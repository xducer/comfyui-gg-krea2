# Krea2 Edit Prep V2 (gg)

Turns an identity image, a scene and up to four references into `model`, `positive` and `negative` for a KSampler. Every image is optional. Connect the same `latent` to the KSampler. Apply the edit LoRAs before this node.

## Inputs

| Input | Use it for | What happens |
| --- | --- | --- |
| `scene` | the place | described and shown aligned with the picture, so its layout is kept |
| `identity` | the person to keep | described to the model and shown beside the picture, so the likeness is kept and the pose is free |
| `reference_1` to `reference_4` | outfits, objects, animals | described only; their layout is free |

## Mask outputs

The green output on each row is the mask used for that image: white is the area kept, and all white means no mask (everything is kept). For the identity it is the head-and-shoulders box. Connect a Preview Mask to check.

## Masks

Any node that outputs a mask works: a painted mask, Mask by Touch, or the keep fields below.

- `identity_mask`: mask the head. The node keeps the box around it, grown to head and shoulders, with everything inside it; a head alone gives a weaker likeness. On a character sheet this picks the portrait.
- `reference_N_mask`: only the masked part is used; the rest is hidden. Mask the clothes when someone else wears them, or that person replaces the identity.
- An empty mask means the whole image.

## Keep fields (SAM 3)

Instead of wiring a mask, type what to keep: `dog`, `head`, or several things like `jacket, jeans, boots`. The node finds them with the SAM 3 checkpoint chosen under **sam_checkpoint**; put `sam3.1_multiplex_fp16.safetensors` (from [Comfy-Org/sam3.1](https://huggingface.co/Comfy-Org/sam3.1), folder `checkpoints`) in `ComfyUI/models/checkpoints` (ComfyUI 0.20 or newer). SAM takes the best match for each name; `face:4` takes up to four. A painted mask wins over the text. The checkpoint is only loaded when a keep field is filled in.

## Controls

- **strength** (the number on each row): drag left or right to change it, double-click to type.
- **scene and identity strength**: 1.0 neutral, above 1 copies the image more closely, 0 describes the image without showing it.
- **reference strength**: below 1 the reference is followed more loosely (at 0.25 a dog keeps its kind but loses its markings and bandana); above about 2 nothing more changes; 0 leaves the reference out.
- **scene_fit**: *crop to fill* crops the scene to the picture's shape so it covers the whole picture. *fit inside* keeps the whole scene; where it doesn't reach, the model invents the rest, often from the references.
- **grounding_px**: the longest side the text encoder sees of each image.
- **rebalance**: 0 is off. Any other value applies Conditioning Krea2 Rebalance's default per-layer weights times that value to `positive` and `negative`; about 0.7 to 0.8 with the V2 LoRAs, 1.0 with V1.2.
- **start_latent**: what the `latent` output holds. *input latent* passes on whatever is connected to the `latent` input, usually an empty latent. Choosing an image crops it to that latent's size and encodes it, so sampling starts from the image and keeps its framing; lower the sampler's denoise for that (for example 0.75). Connect the `latent` output to the sampler's `latent_image`.
- **enable_node**: disabled turns the node into plain text-to-image without rewiring: the images are ignored, the model passes through unchanged and the prompt is encoded as text only. It takes a wire, so one boolean can switch a whole workflow.

The `negative` output is an empty prompt on the same images. It works at any CFG, so Krea 2 Raw at CFG 3 to 4 needs no extra node; at CFG 1 (Turbo) the sampler ignores it.

## Edit LoRAs

Identity Edit V2 + General Edit V2 at about 0.5 to 0.6 each keep a likeness best. Identity Edit V1.2 at 1.0 works, with a weaker likeness.
