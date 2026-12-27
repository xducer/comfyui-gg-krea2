import { app } from "../../scripts/app.js";

// Krea2 Compose: each image's keep text and strength sit on that image's row, beside its sockets,
// instead of in the widget list below. The values stay in the node's own (hidden) widgets.
const LINE = LiteGraph.NODE_SLOT_HEIGHT;
const LABELS = 138;  // room for the socket labels on the left
const MASKS = 20;    // room for the mask output sockets on the right
const FIRST = 4;     // model, clip, vae, latent come before the rows

const ROWS = [
    { input: "scene", lines: 1, choice: "scene_fit", strength: "scene_strength" },
    { input: "identity", lines: 2, keep: "identity_keep", strength: "identity_strength", mask: "identity_mask", hint: "keep, e.g. head" },
    ...[1, 2, 3, 4].map((i) => ({ input: `reference_${i}`, lines: 2, keep: `reference_${i}_keep`, strength: `reference_${i}_strength`,
                                  mask: `reference_${i}_mask`, hint: "keep, e.g. dog" })),
];
const HEIGHT = ROWS.reduce((sum, row) => sum + row.lines, 0) * LINE;

const style = document.createElement("style");
// In the classic view ComfyUI puts DOM widgets in one overlay, [data-testid="dom-widgets"], and the rows lie over the
// socket lines, beside the socket labels. In Nodes 2.0 the same element sits inside the node's widget list, away from
// the sockets, so each row shows its own label there. Styling by ancestor follows a switch between the two views.
const CLASSIC = '[data-testid="dom-widgets"] .gg-krea2-rows';
style.textContent = `
.gg-krea2-rows { box-sizing: border-box; font-size: 11px; overflow: hidden; }
.gg-krea2-rows .row { display: flex; gap: 4px; align-items: center; box-sizing: border-box; height: ${LINE + 6}px; }
.gg-krea2-rows .label { flex: none; width: 92px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: var(--descrip-text); }
.gg-krea2-rows input, .gg-krea2-rows select, .gg-krea2-rows .strength { box-sizing: border-box; height: ${LINE - 2}px; min-width: 0; padding: 0 5px; font: inherit;
    color: var(--input-text); background: var(--comfy-input-bg); border: 1px solid var(--border-color); border-radius: 4px; outline: none; }
.gg-krea2-rows input:focus, .gg-krea2-rows select:focus { border-color: var(--input-text); }
.gg-krea2-rows .keep, .gg-krea2-rows select { flex: 1; }
.gg-krea2-rows .strength { flex: none; width: 54px; text-align: center; }
.gg-krea2-rows div.strength { line-height: ${LINE - 4}px; cursor: ew-resize; user-select: none; touch-action: none; }
.gg-krea2-rows .keep::placeholder { color: var(--descrip-text); opacity: 0.6; }
.gg-krea2-rows.off { opacity: 0.35; }
.gg-krea2-rows.no-sam .keep { opacity: 0.45; }
.gg-krea2-rows .hint { box-sizing: border-box; height: ${LINE}px; line-height: ${LINE}px; padding-right: 8px;
    color: var(--input-text); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
${CLASSIC} { padding-left: ${LABELS}px; }
/* Only the fields take the pointer there, so the sockets and wires under the rows stay the canvas's. */
${CLASSIC}, [data-testid="dom-widgets"] :has(> .gg-krea2-rows) { pointer-events: none !important; }
${CLASSIC} input, ${CLASSIC} select, ${CLASSIC} .strength { pointer-events: auto; }
${CLASSIC} .label { display: none; }
${CLASSIC} .row { align-items: flex-start; height: calc(var(--lines) * ${LINE}px); padding-top: 1px; padding-right: var(--right); }
${CLASSIC} .hint { margin-left: ${10 - LABELS}px; }
`;
document.head.append(style);

function element(tag, props) {
    return Object.assign(document.createElement(tag), props);
}

function build(node) {
    const widget = (name) => node.widgets.find((w) => w.name === name);
    const root = element("div", { className: "gg-krea2-rows" });
    const syncs = [];
    // A field shows its widget's value and writes back to it, so saving, loading and queueing use the widget as always.
    const field = (name, el, parse = (v) => v) => {
        const w = widget(name);
        if (!w) return null;
        w.hidden = true;
        el.title = w.tooltip ?? w.options?.tooltip ?? "";
        // A text field also writes on every keystroke: Ctrl+Enter queues before the field loses focus.
        if (el.tagName === "INPUT") el.oninput = () => { w.value = parse(el.value); };
        el.onchange = () => {
            const old = w.value;
            w.value = parse(el.value);
            el.value = w.value;
            w.callback?.(w.value);
            node.onWidgetChanged?.(w.name, w.value, old, w);
            node.graph?.setDirtyCanvas(true, true);
        };
        syncs.push(() => { el.value = w.value; });
        return el;
    };
    // Like a LoRA Multi-Stack cell: drag left or right to adjust, double-click to type a value.
    const strength = (name) => {
        const w = widget(name);
        if (!w) return null;
        w.hidden = true;
        const view = element("div", { className: "strength", title: `${w.tooltip ?? w.options?.tooltip ?? ""}\ndrag left/right: adjust · double-click: type a value`.trim() });
        const fill = () => { view.textContent = Number(w.value).toFixed(2); };
        const set = (value) => {
            const old = w.value;
            w.value = Math.max(0, Math.round(value * 100) / 100);
            w.callback?.(w.value);
            node.onWidgetChanged?.(w.name, w.value, old, w);
            fill();
            node.graph?.setDirtyCanvas(true, true);
        };
        syncs.push(fill);
        let drag = null;
        view.onpointerdown = (event) => {
            if (event.button) return;
            event.stopPropagation();
            drag = { x: event.clientX, start: Number(w.value) };
            view.setPointerCapture?.(event.pointerId);
        };
        view.onpointermove = (event) => {
            if (!drag) return;
            const dx = event.clientX - drag.x;
            if (!drag.moved && Math.abs(dx) < 4) return;
            drag.moved = true;
            set(drag.start + dx / 200);
        };
        view.onpointerup = view.onpointercancel = () => { drag = null; };
        view.ondblclick = () => {
            const input = element("input", { className: "strength", value: view.textContent });
            let done = false;
            const commit = (save) => {
                if (done) return;
                done = true;
                const number = Number(input.value.trim());
                if (save && input.value.trim() && Number.isFinite(number)) set(number);
                input.replaceWith(view);
            };
            input.onkeydown = (event) => {
                event.stopPropagation();
                if (event.key === "Enter") commit(true);
                if (event.key === "Escape") commit(false);
            };
            input.onblur = () => commit(true);
            view.replaceWith(input);
            input.focus();
            input.select();
        };
        return view;
    };
    const hasMasks = node.outputs?.some((output) => output.name === "identity_mask");
    for (const row of ROWS) {
        const line = element("div", { className: "row" });
        line.style.setProperty("--lines", row.lines);
        line.style.setProperty("--right", `${hasMasks ? MASKS : 8}px`);
        line.append(element("span", { className: "label", textContent: row.input }));
        if (row.keep) line.append(field(row.keep, element("input", { className: "keep", type: "text", placeholder: row.hint })) ?? "");
        if (row.choice) {
            const select = element("select");
            for (const value of widget(row.choice)?.options?.values ?? []) select.append(element("option", { value, textContent: value }));
            line.append(field(row.choice, select) ?? "");
        }
        if (row.strength) line.append(strength(row.strength) ?? "");
        root.append(line);
    }
    // With no SAM 3 checkpoint installed the keep fields can't work: dim them and say what is missing, on the node.
    // ComfyUI's refresh (R) swaps the checkpoint list without rebuilding the node, so this runs again on every
    // draw in the classic view and from refreshComboInNodes below, which Nodes 2.0 needs: it never draws the node.
    const sam = widget("sam_checkpoint");
    const keeps = [...root.querySelectorAll(".keep")];
    const hints = keeps.map((keep) => keep.placeholder);
    // Below the last socket line, so it can use the node's full width.
    const hint = element("div", { className: "hint", textContent: "keep fields need a SAM 3 checkpoint in models/checkpoints",
                                  title: "Download sam3.1_multiplex_fp16.safetensors (see the node's help) into ComfyUI/models/checkpoints, then press R or restart ComfyUI" });
    root.append(hint);
    let noSam = null, flagged = false;
    node.ggSam = () => {
        const values = sam?.options?.values;
        if (!values) return;
        // ComfyUI's refresh flags a node whose model name isn't in the new list, and it can do so after the name
        // was already swapped below. When the frame turns red while the name is fine, have it look again.
        if (!node.has_errors) flagged = false;
        else if (!flagged && values.includes(sam.value)) {
            flagged = true;
            queueMicrotask(() => node.onWidgetChanged?.(sam.name, sam.value, sam.value, sam));
        }
        // A name that isn't in this install's list (another install's folder, a renamed file, or "(not installed)"
        // where a file now is) shows what this install will use. Looked at on every draw: a refresh can change the
        // list without changing its length or first entry.
        if (values.length && !values.includes(sam.value)) {
            const old = sam.value;
            sam.value = values[0];
            // ComfyUI clears a widget's error state (the red frame of a missing model) from this hook.
            node.onWidgetChanged?.(sam.name, sam.value, old, sam);
        }
        const missing = values.some((value) => value.endsWith("(not installed)"));
        if (missing === noSam) return;
        noSam = missing;
        root.classList.toggle("no-sam", noSam);
        hint.style.display = noSam ? "" : "none";
        keeps.forEach((keep, i) => { keep.placeholder = noSam ? "needs a SAM 3 checkpoint" : hints[i]; });
        node.graph?.setDirtyCanvas(true, true);
    };
    node.ggSam();
    // Nodes 2.0 shows one line per row; the classic rows are as tall as their socket lines.
    const height = () => (LiteGraph.vueNodesMode ? ROWS.length * (LINE + 6) : HEIGHT) + (noSam ? LINE : 0);
    const rows = node.addDOMWidget("rows", "gg_krea2_rows", root, { serialize: false, margin: 0, getMinHeight: height, getMaxHeight: height });
    rows.serialize = false;
    // The rows lie over the socket lines, so the canvas hands a click there to this widget: web/invert.js gets it for its switches.
    rows.onPointerDown = (pointer, clicked, canvas) => node.ggInvertAt?.([canvas.graph_mouse[0] - node.pos[0], canvas.graph_mouse[1] - node.pos[1]]);
    // A fixed size, not a layout size: Nodes 2.0 lets a widget that has a layout size grow with the node, which
    // opened a gap between the rows and the prompt when the node was made taller. The canvas adds 4 px to this.
    rows.computeLayoutSize = undefined;
    rows.computeSize = () => [0, height() - 4];
    // ComfyUI sizes a DOM widget from widget.width, else from the node's rendered width, which is the larger of
    // node.size and a measured content size and so can be wider than the body the canvas draws. The rows must
    // match the sockets, which sit at node.size.
    Object.defineProperty(rows, "width", { get: () => node.size[0], configurable: true });
    // First in the list, so it starts right under the four plain sockets and the remaining widgets follow it.
    node.widgets.unshift(node.widgets.pop());
    node.widgets_start_y = FIRST * LINE + 4;
    // With the node disabled the rows do nothing, so they are dimmed.
    const use = widget("enable_node");
    if (use) {
        const changed = use.callback;
        use.callback = function () {
            changed?.apply(this, arguments);
            root.classList.toggle("off", !use.value);
        };
        syncs.push(() => root.classList.toggle("off", !use.value));
    }
    node.ggSync = () => { syncs.forEach((sync) => sync()); node.ggSam(); };
    node.ggSync();
}

// Each mask output socket sits on the right end of its row, unlabelled: the row says which image it belongs to
// and the socket colour says mask.
function placeMasks(node) {
    // The latent output sits opposite the latent input.
    const latent = node.outputs?.find((o) => o.name === "latent");
    if (latent) latent.pos = [node.size[0] - 9, (FIRST - 1 + 0.7) * LINE];
    let line = FIRST;
    for (const row of ROWS) {
        const output = node.outputs?.find((o) => o.name === row.mask);
        if (output) {
            // 9 px in from the edge, where the canvas puts every other output.
            output.pos = [node.size[0] - 9, (line + 0.7) * LINE];
            if (!Object.hasOwn(output, "renderingLabel")) Object.defineProperty(output, "renderingLabel", { get: () => "", configurable: true });
        }
        line += row.lines;
    }
}

function composeNodes(graph, found = []) {
    for (const node of graph?.nodes ?? []) {
        if (node.ggSam) found.push(node);
        if (node.subgraph) composeNodes(node.subgraph, found);
    }
    return found;
}

app.registerExtension({
    name: "gg.krea2.Compose",
    // Called after a refresh has given the widgets their new lists. ComfyUI's own check for missing models follows
    // it and can flag a node a moment later, so look again shortly after.
    refreshComboInNodes() {
        const check = () => composeNodes(app.rootGraph ?? app.graph).forEach((node) => node.ggSam());
        check();
        for (const delay of [300, 1500]) setTimeout(check, delay);
    },
    beforeRegisterNodeDef(nodeType, nodeData) {
        if (nodeData.name !== "Krea2Compose") return;
        const created = nodeType.prototype.onNodeCreated;
        nodeType.prototype.onNodeCreated = function () {
            created?.apply(this, arguments);
            build(this);
            this.setSize([Math.max(this.size[0], LABELS + 230), this.computeSize()[1]]);
        };
        const configured = nodeType.prototype.onConfigure;
        nodeType.prototype.onConfigure = function () {
            configured?.apply(this, arguments);
            this.ggSync?.();
        };
        // Placed on every draw, not on resize: a width set without a resize event (loading, another extension) would
        // leave the sockets where the old edge was.
        const drawn = nodeType.prototype.onDrawForeground;
        nodeType.prototype.onDrawForeground = function () {
            drawn?.apply(this, arguments);
            if (!this.ggSync) return;
            this.ggSam();
            if (!this.flags?.collapsed) placeMasks(this);
        };
    },
});
