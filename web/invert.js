import { app } from "../../scripts/app.js";

// Every mask input of the gg nodes has an invert switch on its socket row, shown while the mask is connected.
// Its value is the node's (hidden) widget invert_<mask input>.
const NODES = ["Krea2EditPrep", "Krea2Compose", "Krea2CharacterSheet", "GGStitchImagesMasks"];
const invertOf = (node, input) => input.link != null && node.widgets.find((widget) => widget.name === `invert_${input.name}`);
const text = (widget) => (widget.value ? "inverted" : "invert");

function flip(node, widget) {
    widget.value = !widget.value;
    widget.callback?.(widget.value);
    node.graph?.setDirtyCanvas(true, true);
}

// Nodes 2.0 draws the socket rows as elements: the switch is put into the row, again whenever the frontend redraws it.
const style = document.createElement("style");
style.textContent = `
.gg-krea2-invert { flex: none; margin-left: 8px; padding: 0 6px; font-size: 10px; line-height: 13px; border: 1px solid currentColor;
    border-radius: 7px; cursor: pointer; opacity: 0.4; }
.gg-krea2-invert:hover { opacity: 0.7; }
.gg-krea2-invert.on { opacity: 1; }
`;
document.head.append(style);

function place() {
    if (!LiteGraph.vueNodesMode) return;
    for (const node of app.canvas?.graph?.nodes ?? []) {
        if (!NODES.includes(node.comfyClass)) continue;
        for (const dot of document.querySelectorAll(`[data-node-id="${node.id}"] .lg-slot--input [data-slot-key]`)) {
            const input = node.inputs[Number(dot.dataset.slotKey.split("-in-")[1])];
            const row = dot.closest(".lg-slot");
            let button = row.querySelector(".gg-krea2-invert");
            const widget = input && invertOf(node, input);
            if (!widget) {
                button?.remove();
                continue;
            }
            if (!button) {
                button = Object.assign(document.createElement("span"), { className: "gg-krea2-invert", title: "use what is outside this mask instead" });
                button.onpointerdown = (event) => event.stopPropagation();
                button.onclick = (event) => {
                    event.stopPropagation();
                    flip(node, button.ggWidget);
                    place();
                };
                row.append(button);
            }
            button.ggWidget = widget;
            if (button.textContent !== text(widget)) button.textContent = text(widget);
            if (button.classList.contains("on") !== widget.value) button.classList.toggle("on", widget.value);
        }
    }
}

app.registerExtension({
    name: "gg.krea2.invert",
    setup() {
        let queued = false;
        new MutationObserver(() => {
            if (queued || !LiteGraph.vueNodesMode) return;
            queued = true;
            requestAnimationFrame(() => { queued = false; place(); });
        }).observe(document.body, { childList: true, subtree: true });
    },
    nodeCreated(node) {
        if (!NODES.includes(node.comfyClass)) return;
        for (const widget of node.widgets) if (widget.name.startsWith("invert_")) widget.hidden = true;
        const onConnectionsChange = node.onConnectionsChange;
        node.onConnectionsChange = function (...args) {
            onConnectionsChange?.apply(this, args);
            requestAnimationFrame(place);
        };
        // The classic view draws the socket rows on the canvas: the switch is drawn after the socket's label.
        let switches = [];
        const onDrawForeground = node.onDrawForeground;
        node.onDrawForeground = function (ctx, ...rest) {
            onDrawForeground?.call(this, ctx, ...rest);
            switches = [];
            if (LiteGraph.vueNodesMode || this.flags.collapsed) return;
            ctx.save();
            ctx.textAlign = "left";
            ctx.textBaseline = "middle";
            ctx.fillStyle = ctx.strokeStyle = LiteGraph.NODE_TEXT_COLOR;
            this.inputs.forEach((input, slot) => {
                const widget = invertOf(this, input);
                if (!widget) return;
                ctx.font = `${LiteGraph.NODE_SUBTEXT_SIZE}px Arial`;
                const x = 20 + ctx.measureText(input.label ?? input.name).width + 8;
                const y = this.getInputPos(slot)[1] - this.pos[1] - 7;
                ctx.font = "10px Arial";
                const width = ctx.measureText(text(widget)).width + 12;
                ctx.globalAlpha = widget.value ? 1 : 0.4;
                ctx.beginPath();
                ctx.roundRect(x, y, width, 14, 7);
                ctx.stroke();
                ctx.fillText(text(widget), x + 6, y + 7.5);
                switches.push({ x, y, width, widget });
            });
            ctx.restore();
        };
        const at = (pos) => switches.find((s) => pos[0] >= s.x && pos[0] <= s.x + s.width && pos[1] >= s.y && pos[1] <= s.y + 14);
        const onMouseMove = node.onMouseMove;
        node.onMouseMove = function (event, pos, ...rest) {
            onMouseMove?.call(this, event, pos, ...rest);
            // A hand over the switch. The canvas sets its own cursor after this handler on every move, so the hand goes
            // in once it is done, through the canvas's setter (it caches the cursor it set).
            if (at(pos)) queueMicrotask(() => app.canvas?._setCursor?.("pointer"));
        };
        // True when the position, relative to the node, was on a switch. Compose calls it too: there a click on a
        // socket row goes to the widget that holds the rows, not to onMouseDown.
        node.ggInvertAt = (pos) => {
            const hit = at(pos);
            if (hit) flip(node, hit.widget);
            return !!hit;
        };
        const onMouseDown = node.onMouseDown;
        node.onMouseDown = function (event, pos, ...rest) {
            return node.ggInvertAt(pos) || onMouseDown?.call(this, event, pos, ...rest);
        };
    },
});
