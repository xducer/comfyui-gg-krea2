# Krea2 Compose

**Krea2 Compose (gg)** builds one picture from several images with different roles: a scene, a person to keep, and up to four references such as outfits, objects or animals. Each image has its own row on the node, and you can cut each one down to the part you want.

> [!IMPORTANT]
> **Krea2 Compose needs the Krea 2 edit LoRAs**, loaded before the node: [Identity Edit V2](https://huggingface.co/conradlocke/krea2-identity-edit/blob/main/krea2_identity_edit_v2.safetensors) and [General Edit V2](https://huggingface.co/conradlocke/krea2-identity-edit/blob/main/krea2_general_edit_v2.safetensors) at 0.5 each, or [Identity Edit V1.2](https://huggingface.co/conradlocke/krea2-identity-edit/blob/main/krea2_identity_edit_v1_2.safetensors) alone at 1.0. Without them only the prompt works properly: reference images come out pasted in, distorted or missing. See [Requirements](../README.md#requirements).
>
> **Optional, for the keep fields:** [`sam3.1_multiplex_fp16.safetensors`](https://huggingface.co/Comfy-Org/sam3.1/blob/main/checkpoints/sam3.1_multiplex_fp16.safetensors) in `ComfyUI/models/checkpoints`. Without it, typing what to keep doesn't work; wired masks and everything else do. See [Keep fields](#keep-fields).

> [!NOTE]
> **New in 0.6.1:** a mask painted on the identity is used as painted, like the masks on the references. Before, the node kept the head-and-shoulders box around it. Paint the head with its hair and the shoulders; see [Masks](#masks).

This is the full guide. For installation and the models you need, see the [README](../README.md). The node also has a short built-in reference: select it and click the info button in the toolbar above it.

![A ComfyUI workflow around Krea2 Compose: six Load Image nodes (a woman with a ponytail, a grey-haired man, a dog with a red scarf, a close-up of cream sheepskin, a penthouse room at night and a model in a white t-shirt and red patterned pajamas) feed the scene, identity and four reference rows, with the keep fields set to face, dog, man, and pajamas, t-shirt; the sheepskin has no keep word and a strength of 1.30. Three Preview Mask nodes show the dog cut out in white, the sheepskin all white and the clothes cut out in white. The result shows the woman, with braided hair and a tiara, in the t-shirt and pajamas with a glass of red wine, and the man in a beige jacket on a fluffy cream sofa in the penthouse, with the dog between them.](../assets/readme/compose.png)

*Six images, one picture: the room as `scene`, the woman as `identity`, and the dog, sofa, man and outfit as references, each cut down to the part named in its keep field. The three previews are the masks the node used for the dog, the sofa and the clothes. 8 steps, CFG 1, 1248 × 832, `rebalance` 1.25. All input images were generated.*

## Wiring

- **Into the node:** `model` (Krea 2 with the edit LoRAs and any other LoRAs applied), `clip`, `vae`, `latent`, the prompt, and any of the images.
- **Out to the KSampler:** `model`, `positive`, `negative` and `latent`.

Connect an Empty Latent of the size you want to the `latent` input, and the node's `latent` output to the KSampler's `latent_image`. Seed, steps and sampler stay on the KSampler.

The `negative` output is an empty prompt on the same images. It works at any CFG, so Krea 2 Raw at CFG 3 to 4 needs no extra node; at CFG 1 (Turbo) the sampler ignores it.

Every image is optional. With none connected the node is plain text-to-image.

## The rows

| Row | Use it for | What happens |
| --- | --- | --- |
| `scene` | the place | described to the model and shown aligned with the picture, so its layout is kept |
| `identity` | the person to keep | described and shown beside the picture, so the likeness is kept and the pose is free |
| `reference_1` to `reference_4` | outfits, objects, animals | described only; their layout is free |

In the prompt, "the first image", "the second image" count the connected images in this order: scene, identity, then the references by number. An image that isn't connected, or a reference at strength 0, is not counted.

## Keep fields

By default the whole image is used. The identity and reference rows each have a keep field (the scene is always used whole, cropped only by `scene_fit`). To use only part of an image, type what to keep in the field on its row: `dog`, `bottle`, `sofa`. The rest of the image is hidden, so a dog photo doesn't bring its forest along.

- Several things at once: `jacket, jeans, boots`.
- The best match for each name is taken; `face:4` takes up to four.
- For the identity, `head` picks the portrait on a character sheet. A head sheet from Krea2 Character Sheet (`views` set to *head*) can be connected as it is; if it shows clothes, paint the heads in `identity_mask`. The node then keeps the head and shoulders around it, which gives a better likeness than the head alone. `face` gives a smaller area than `head`.

The keep fields use ComfyUI's built-in SAM 3 (ComfyUI 0.20 or newer). Put `sam3.1_multiplex_fp16.safetensors` from [Comfy-Org/sam3.1](https://huggingface.co/Comfy-Org/sam3.1) (folder `checkpoints`) in `ComfyUI/models/checkpoints`, press R or restart ComfyUI, and pick it under `sam_checkpoint`. It is loaded only when a keep field is filled in. Without it the node says so under its rows and the keep fields are dimmed; everything else works. A workflow that names a SAM file you don't have uses the SAM 3 file you do have.

## Masks

A mask does the same job as a keep word, without SAM. The identity and reference rows each have a mask input; the scene has none. Paint it in the mask editor of the picture's Load Image node (right-click → Open in MaskEditor) and connect that node's `MASK` to the row's mask input. Any node that outputs a mask works.

- A painted mask wins over the keep word on the same row.
- An empty mask (nothing painted) means the whole image, so leaving `MASK` connected is safe. A picture with transparency is the exception: Load Image makes the transparent area its mask, so that area would be what is kept.
- Only the masked part is used; the rest is hidden.
- A connected mask has a small **invert** switch beside its socket. Click it and it reads *inverted*: the part outside the mask is used instead. Use it for a picture with transparency, where Load Image masks the transparent area.
- Leave unpainted what the prompt should replace, such as eye make-up: the model then takes it from the prompt.
- On the **identity**:
  - Paint the head with its hair and the shoulders: the face alone gives a weaker likeness. Unpainted hair comes out bald unless the prompt describes hair.
  - Paint the person, not the background: with the background painted the model tends to copy the photo as it is, grey holes included.
  - Name a background in the prompt, or the grey around the person can become the backdrop.
  - A keep word works differently here: the node keeps the head and shoulders around what SAM finds.

This is different from Krea2 Edit Prep, where a mask only limits where an image's boost applies.

### Mask outputs

The green output on the right of the identity row and of each reference row is the mask the node used for that image. The scene row has none. Connect a Preview Mask to check a keep word.

- White is the area kept.
- All white means the whole image was used: no mask, or SAM did not find the keep word.

## Strength

Each row has a strength. Drag it left or right, or double-click to type a value.

| Row | Above 1 | Below 1 | 0 |
| --- | --- | --- | --- |
| `scene`, `identity` | copies the image more closely | copies it more loosely | describes the image without showing it |
| a reference | no further change above about 2 | follows it more loosely: at 0.25 a dog keeps its kind but loses its markings | leaves the reference out |

Turning one reference far down can shift other details of the picture.

## Other settings

- **scene_fit**: *crop to fill* crops the scene to the picture's shape so it covers the whole picture. *fit inside* keeps the whole scene; where it doesn't reach, the model invents the rest, often from the references.
- **grounding_px**: the size the text encoder sees of each image: at most the area of a square with this side, so a wide or tall image keeps as many pixels as a square one.
- **rebalance**: 0 is off. Any other value applies the default per-layer weights of Conditioning Krea2 Rebalance by nova452 ([Rebalance-Pack](https://github.com/nova452/Rebalance-Pack)) times that value, to `positive` and `negative`.
- **start_latent**: what the `latent` output holds. *input latent* passes on whatever is connected to the `latent` input, usually an empty latent. Choosing an image crops it to that latent's size and encodes it, so sampling starts from the image and keeps its framing; lower the sampler's denoise for that, for example to 0.75. The image is used as connected, before any mask or keep word. If the chosen image isn't connected, the input latent is passed on.
- **enable_node**: disabled turns the node into plain text-to-image without rewiring: the images are ignored, the model passes through unchanged and the prompt is encoded as text only. It takes a wire, so one boolean can switch a whole workflow.

## Edit LoRAs

Identity Edit V2 and General Edit V2 at about 0.5 to 0.6 each keep a likeness best. Identity Edit V1.2 at 1.0 works, with a weaker likeness.

## Troubleshooting

| What you see | Try |
| --- | --- |
| Another person's face or hair replaces the identity | A reference shows that person. Keep only what you want from it, for example `jacket, jeans` for clothes worn by someone else. |
| Something from a reference's background appears (a forest behind the dog) | Give that reference a keep word or a mask. |
| The likeness is weak | Use `head`, not `face`, on the identity row; use the V2 edit LoRAs; raise the identity strength a little. |
| Part of the scene is invented | Set `scene_fit` to **crop to fill**. |
| The keep fields are dimmed | No SAM 3 checkpoint is installed. See [Keep fields](#keep-fields). |
| A mask output is all white although a keep word is set | SAM did not find it. Try another word, or paint a mask. |
| With many images, one is missing or appears twice | This can happen when many images are used. Run another seed, or use fewer references. |
