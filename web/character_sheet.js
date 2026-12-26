import { app } from "../../scripts/app.js";

const PICTURE = "$$canvas-image-preview";  // the widget the frontend adds for a node's picture in the classic view
const PICTURE_HEIGHT = 240;
const HEAD_VIEWS = "head: front, three-quarter, side";
const UNUSED_FOR_HEADS = ["body", "outfit"];  // the node leaves these out of a head sheet
// Above these sizes the model adds panels: tested at 2 (heads) and 3 (full sheets). The node doesn't cap the size, it says so.
const LARGEST = { heads: 1.75, sheet: 2.95 };

app.registerExtension({
    name: "ggkrea2.CharacterSheet",
    nodeCreated(node) {
        if (node.comfyClass !== "Krea2CharacterSheet") return;

        // The classic view doesn't name text boxes once they are filled in: the names go in the gap above each box.
        const onDrawForeground = node.onDrawForeground;
        node.onDrawForeground = function (ctx) {
            onDrawForeground?.apply(this, arguments);
            if (this.flags.collapsed || LiteGraph.vueNodesMode) return;
            ctx.save();
            ctx.font = `11px ${LiteGraph.NODE_FONT}`;
            ctx.fillStyle = LiteGraph.WIDGET_SECONDARY_TEXT_COLOR;
            ctx.textAlign = "left";
            ctx.textBaseline = "alphabetic";
            for (const widget of this.widgets) {
                if (widget.type !== "customtext") continue;
                ctx.fillText(widget.name, 12, widget.y + 6);
                // The frontend puts the tooltip on the box's frame, where a page-wide [title]:hover::after style, as in
                // skbundle, shows it a second time. On the box itself, as in Krea2 Compose, it shows once.
                const frame = widget.element.parentElement;
                if (frame?.title) {
                    widget.element.title = frame.title;
                    frame.removeAttribute("title");
                }
            }
            ctx.restore();
        };

        // Head views don't use body and outfit, so those boxes are dimmed; they stay editable. The classic view's box
        // is the widget's own element. Nodes 2.0 draws its own boxes and redraws them, so there a style rule does it.
        const views = node.widgets.find((w) => w.name === "views");
        const megapixels = node.widgets.find((w) => w.name === "megapixels");
        const rule = document.head.appendChild(document.createElement("style"));
        node.ggHeads = () => {
            const heads = views.value === HEAD_VIEWS;
            const unused = node.widgets.filter((w) => UNUSED_FOR_HEADS.includes(w.name));
            for (const widget of unused) widget.element.style.opacity = heads ? 0.35 : "";
            rule.textContent = heads ? unused.map((w) => `[data-node-id="${node.id}"] [data-widget-name="${w.name}"]`).join(", ") + " { opacity: 0.35; }" : "";
            const large = megapixels.value > (heads ? LARGEST.heads : LARGEST.sheet);
            megapixels.label = large ? "megapixels: extra panels" : undefined;
        };
        for (const widget of [views, megapixels]) {
            const changed = widget.callback;
            widget.callback = function () {
                changed?.apply(this, arguments);
                node.ggHeads();
            };
        }
        const onConfigure = node.onConfigure;
        node.onConfigure = function () {
            onConfigure?.apply(this, arguments);
            node.ggHeads();
        };
        const onRemoved = node.onRemoved;
        node.onRemoved = function () {
            onRemoved?.apply(this, arguments);
            rule.remove();
        };
        // A new node gets its id after it is created.
        setTimeout(node.ggHeads, 300);

        // With a painted mask the node shows the cut-out. The picture gets its own strip below the widgets: the node
        // grows by it, so the text boxes keep their size and still share whatever height the node is given.
        const picture = () => node.widgets.find((w) => w.name === PICTURE);
        const addCustomWidget = node.addCustomWidget;
        node.addCustomWidget = function (widget) {
            const [width, height] = this.size;
            const added = addCustomWidget.apply(this, arguments);
            if (widget.name === PICTURE) {
                added.computeSize = () => [0, PICTURE_HEIGHT];
                this.setSize([width, height + PICTURE_HEIGHT + 4]);  // the canvas adds 4 to every widget
            }
            return added;
        };
        // Saved without the strip: a workflow opens without the picture, and the strip comes back with it.
        const onSerialize = node.onSerialize;
        node.onSerialize = function (data) {
            onSerialize?.apply(this, arguments);
            if (picture()) data.size = [this.size[0], this.size[1] - PICTURE_HEIGHT - 4];
        };
        // Without a mask the node returns an empty list, on which the classic view would keep the last picture.
        const onExecuted = node.onExecuted;
        node.onExecuted = function (output) {
            onExecuted?.apply(this, arguments);
            if (output?.images?.length || !this.imgs?.length) return;
            this.imgs = undefined;
            this.images = undefined;
            const shown = picture();
            if (shown) {
                this.removeWidget(shown);
                this.setSize([this.size[0], this.size[1] - PICTURE_HEIGHT - 4]);
            }
            this.setDirtyCanvas(true, true);
        };
    },
});
