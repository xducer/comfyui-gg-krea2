import { app } from "../../scripts/app.js";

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
            for (const widget of this.widgets) if (widget.type === "customtext") ctx.fillText(widget.name, 12, widget.y + 6);
            ctx.restore();
        };

        // With a painted mask the node shows the cut-out, otherwise it returns an empty list. The classic view keeps
        // the last picture on an empty list, so it is taken off here, with the widget the frontend adds for it.
        const onExecuted = node.onExecuted;
        node.onExecuted = function (output) {
            onExecuted?.apply(this, arguments);
            if (output?.images?.length || !this.imgs?.length) return;
            this.imgs = undefined;
            this.images = undefined;
            const preview = this.widgets.find((w) => w.name === "$$canvas-image-preview");
            const height = this.size[1] - (preview?.computedHeight ?? 0);
            if (preview) this.removeWidget(preview);
            this.setSize([this.size[0], Math.max(height, this.computeSize()[1])]);
            this.setDirtyCanvas(true, true);
        };
    },
});
