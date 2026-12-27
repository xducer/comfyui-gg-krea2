# Stitch Images and Masks (gg)

Puts two or more images into one picture: side by side, one under the other or in a grid. An image with a painted mask is cut out first: only the masked part is used, on grey, cropped to it. An image with no mask, or an empty one, is used whole. The node shows the stitched picture when it has run.

Use it to hand several pictures, or parts of them, to one image input.

## Inputs

- **image_1, image_2, ...**: the pictures, in order. A new pair of sockets appears when the last pair is used.
- **mask_1, mask_2, ...**: optional. `mask_1` belongs to `image_1`, and so on; connect only the ones you need.
- **invert**: a small switch beside each connected mask socket. Click it and it reads *inverted*: the part outside the mask is used instead. Use it when the cut-out comes out as the grey shape of what you wanted.
- **direction**: *right* puts each next picture to the right, *down* puts it below. *grid* makes rows: two pictures a row for up to four, three for up to nine, and so on. Use it for four or more pictures, where *right* would give a long thin strip.

## Outputs

- **image**: the stitched picture.
- **mask**: the area each picture fills in it: white for a whole picture, the cropped mask for a cut-out.

## Sizes

Going right, every picture or cut-out is resized to the height of the first; going down, to its width. Proportions are kept.

In a grid, each row is put together like *right*, and the rows are then resized to the width of the first. A last row with fewer pictures is not blown up to fill the width: the space to its right is grey.
