# Changelog

## 0.7.1 (unreleased)

- Krea2 Compose and Krea2 Character Sheet: the part of a reference or outfit picture that its mask leaves out is no longer passed on to the model. Before, the model was shown that part as flat grey and sometimes painted it into the result: a grey silhouette beside the person or a blank grey face, most often when the mask removed something from the middle of the picture, such as a painted face with the invert switch on. In tests this happened in 7 of 36 pictures before and in none after. The masks and the node's previews are unchanged; with a mask on a reference or outfit picture the same seed now gives a different picture. The identity picture, the photo of Character Sheet and Krea2 Edit Prep are unchanged.

## 0.7.0 (2026-12-27)

- Krea2 Character Sheet: `views` has a fourth choice, *head: front, three-quarter, side*. It makes a head sheet, 2096 × 880 at the default size: three close-ups of the head and neck, from the front, turned halfway and in profile. `body`, `outfit`, `outfit_image` and `outfit_mask` are not used for it, and the `body` and `outfit` boxes are dimmed; `details` is used. The `megapixels` field reads *megapixels: above max* above 1.75, for every choice of `views`: larger sizes are used as set, but the number of panels gets unreliable (with four views an extra panel on about one sheet in four at 2 and on nearly all at 2.5). A head sheet can serve as the photo for a full sheet or as the identity in Krea2 Compose. Existing workflows are unchanged.
- New node Stitch Images and Masks (gg): joins two or more images to the right, downwards or in a grid, resized to the height or width of the first. `mask_1` belongs to `image_1` and so on; an image with a painted mask is cut out first (the masked area on grey, cropped to it), one without is used whole. Each connected mask has an invert switch. A new pair of sockets appears when the last pair is used. Outputs the stitched picture and a mask of the area each image fills in it; the node shows the stitched picture.
- Krea2 Compose, Krea2 Edit Prep and Krea2 Character Sheet: each mask input has an invert switch beside its socket, shown while the mask is connected. Inverted, the part outside the mask is used. The values are new inputs at the end of each node (`invert_identity_mask`, `invert_reference_N_mask`, `invert_image_mask`, `invert_image_b_mask`, `invert_mask`, `invert_outfit_mask`), off by default, so saved workflows load unchanged.
- Krea2 Compose, Krea2 Edit Prep and Krea2 Character Sheet: the picture the text encoder sees of each image is now limited by area, not by its longest side. `grounding_px` 1024 means at most the pixels of 1024 × 1024 in any shape (Character Sheet uses 1024, fixed). Square images are treated as before; wide and tall ones, such as stitched outfit photos or a head sheet, keep more pixels, so small details of an outfit picture come through better. Sheets with such images take a little longer, and the same seed gives a slightly different picture than in 0.6.1.

## 0.6.1 (2026-12-10)

- Krea2 Compose: a mask on the identity is used as painted, as on the references, and the rest of the picture is hidden. Before, the node kept the head-and-shoulders box around it. Paint the head with its hair and the shoulders for the best likeness. A keep word on the identity works as before.

## 0.6.0 (2026-12-10)

- Krea2 Character Sheet: optional `outfit_image` and `outfit_mask`. The character wears the clothes from the picture, laid out, on a mannequin or worn by someone else (mask the clothes then); `outfit` can add what the picture doesn't show. The node shows both masked parts after a run.
- The Character Sheet example workflow uses an outfit picture, `outfit.png`, and three views.

## 0.5.0 (2026-12-10)

- New node **Krea2 Character Sheet**: a portrait and full-body front, side and back views of one character in one picture, from a photo and short texts for the body, outfit and details. `views` chooses between all four and three of them. A mask picks the character out of a busier photo; `megapixels` and `multiple` set the size, and `rebalance` works as in Krea2 Compose. Comes with an example workflow. Krea2 Compose and Krea2 Edit Prep are unchanged.

## 0.4.1 (included in 0.5.0)

- The README, both guides, both help panels and both example workflows now say up front that the nodes need the Krea 2 edit LoRAs, with direct download links. Without them only the prompt works properly; reference images come out pasted in, distorted or missing.
- The example workflows load the LoRAs straight from `ComfyUI/models/loras/`, without a subfolder. The README shows how the two Load LoRA nodes look.
- Fixed: in the Nodes 2.0 view, making a Krea2 Compose node taller opened a gap between its rows and the prompt. Only the prompt grows now.

## 0.4.0 (2026-11-28)

Adds Krea2 Compose; existing Krea2 Edit Prep workflows remain compatible.

- New node **Krea2 Compose**: a scene, an identity image and up to four references (outfits, objects, animals), one row each with its own strength. Krea2 Edit Prep is unchanged.
  - Type what to keep from an image (`dog`, `head`, `jacket, jeans, boots`) and the rest of it is hidden; needs a SAM 3 checkpoint in `models/checkpoints`, chosen under `sam_checkpoint`. A wired mask does the same.
  - On the identity image the mask picks the head, for example on a character sheet, and the node keeps the head and shoulders around it.
  - `scene_fit`: crop the scene to the picture's shape (default) or fit it inside.
  - A mask output per row shows what was used from that image.
  - `rebalance`: the Rebalance per-layer weights as one number, 0 = off.
  - `start_latent` and a `latent` output: start sampling from one of the images, at the size of the connected latent.
  - `enable_node` set to disabled makes the node plain text-to-image without rewiring; it takes a wire, so one boolean can switch a workflow.
  - The negative is an empty prompt on the same images, so it works at any CFG (Krea 2 Raw at CFG 3 to 4) without a setting.
- Example workflows for both nodes in the Templates browser, with their input images and a note on the models they need.
- README: which node to use for what; the Identity Edit V1.2 LoRA is named next to the V2 LoRAs where both work, including its license.

## 0.3.1 (2026-10-30)

- New `image_use` and `image_b_use` (default **grounding + pixels**, as before): use an image for its grounding only (objects, outfits, scenes by meaning, layout free, faster) or its pixels only (e.g. a face). See Grounding and pixels in the README.
- Fixed: streaks along the right or bottom edge at output sizes that aren't a multiple of 16. The engine now pads like ComfyUI's native Krea 2 model ([krea2edit#35](https://github.com/lbouaraba/comfyui-krea2edit/issues/35)).
- The node moved from **krea2edit → gg** to **krea2 → gg** in the node menu. Saved workflows are unaffected.
- A quick reference in the node's help panel (select the node, click the info button): common setups, one line per control, V1.2 vs V2 edit LoRAs.

## 0.3.0 (2026-10-29)

- comfyui-krea2edit is no longer needed: its edit engine is included in this pack.
- Node ID, inputs, outputs and defaults are unchanged, so saved workflows keep working. Output was pixel-identical to 0.2.1 in regression tests with the V1.2 and V2 edit LoRAs.
- License changed from Apache-2.0 to GPL-3.0.

## 0.2.1 (2026-10-27)

- The README and tooltips name the Identity Edit V1.2 LoRA.

## 0.2.0 (2026-10-26)

- Built-in Rebalance option (`rebalance`, `rebalance_multiplier`).

## 0.1.1 (2026-10-26)

- Clear errors when comfyui-krea2edit is missing or older than 2.0.0.

## 0.1.0 (2026-10-26)

- First release: zero, one or two reference images, with per-image boosts, masks and positions.
