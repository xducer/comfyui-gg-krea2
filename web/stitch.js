import { app } from "../../scripts/app.js";

// Stitch Images and Masks: the node declares many image + mask pairs; only the pairs in use and one free pair are shown.
// 0 for the inputs that belong to the widgets.
const number = (input) => Number(input.name.match(/^(?:image|mask)_(\d+)$/)?.[1] ?? 0);

app.registerExtension({
    name: "gg.krea2.stitch",
    nodeCreated(node) {
        if (node.comfyClass !== "GGStitchImagesMasks") return;
        const pairs = Math.max(...node.inputs.map(number));
        node.ggPairs = () => {
            const used = Math.max(0, ...node.inputs.filter((input) => input.link != null).map(number));
            const shape = node.inputs.find((input) => input.name === "mask_1").shape;
            const shown = Math.min(pairs, Math.max(2, used + 1));
            for (let slot = node.inputs.length - 1; slot >= 0; slot--) if (number(node.inputs[slot]) > shown) node.removeInput(slot);
            for (let n = Math.max(...node.inputs.map(number)) + 1; n <= shown; n++) {
                node.addInput(`image_${n}`, "IMAGE", { shape });
                node.addInput(`mask_${n}`, "MASK", { shape });
            }
        };
        node.ggPairs();
        // The size was worked out for every declared pair and its invert widget, which web/invert.js hides for its switches.
        for (const widget of node.widgets) if (widget.name.startsWith("invert_")) widget.hidden = true;
        node.setSize([node.size[0], node.computeSize()[1]]);
        const onConnectionsChange = node.onConnectionsChange;
        node.onConnectionsChange = function (...args) {
            onConnectionsChange?.apply(this, args);
            // A graph being loaded sets its links one by one: the pairs are set once it is done, in onConfigure.
            if (!app.configuringGraph) queueMicrotask(node.ggPairs);
        };
        const onConfigure = node.onConfigure;
        node.onConfigure = function (...args) {
            onConfigure?.apply(this, args);
            node.ggPairs();
        };
    },
});
