// DOM references
const statusEl = document.querySelector("#status");
const typing = document.querySelector("#typing");
const instrument = document.querySelector("#instrument");

// Send a musical event to the SunVox backend.
// Pass an event object; the backend interprets its properties.
// Notes use SunVox numbering; duration is in seconds.
async function playInstrument(params) {
    const response = await fetch("/play", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(params)
    });

    if (!response.ok) {
        throw Error(await response.text());
    }

    return response.json();
}

// Load a project and expose its modules in the interface.
async function loadProject(file) {
    if (!file) return;

    typing.disabled = true;
    statusEl.textContent = "Loading…";

    try {
        const data = new FormData();
        data.append("project", file);

        const r = await fetch("/load", {
            method: "POST",
            body: data
        });

        if (!r.ok) {
            throw Error(await r.text());
        }

        const result = await r.json();

        instrument.replaceChildren(
            ...result.modules.map(m => new Option(m.name, m.id))
        );

        document.querySelector("#modules").textContent = result.modules
            .map(m => m.id + " : " + m.name)
            .join("\n");

        typing.disabled = !result.modules.length;
        statusEl.textContent = "Loaded " + file.name;
        typing.focus();
    } catch (e) {
        statusEl.textContent = e.message;
    }
}

// Project selection and drag-and-drop.
document.querySelector("#file").addEventListener("change", e => {
    loadProject(e.target.files[0]);
});

const drop = document.querySelector("#drop");

drop.addEventListener("dragover", e => {
    e.preventDefault();
});

drop.addEventListener("drop", e => {
    e.preventDefault();
    loadProject(e.dataTransfer.files[0]);
});

// Forward raw keyboard events to the editable mapping.js.
function dispatchKey(handler, event) {
    Promise.resolve().then(() => handler(event)).catch(err => {
        statusEl.textContent = err.message;
    });
}

const heldKeys = new Map();

typing.addEventListener("keydown", event => {
    if (event.repeat || heldKeys.has(event.code)) return;
    heldKeys.set(event.code, event);
    dispatchKey(onKeyDown, event);
});

window.addEventListener("keyup", event => {
    if (!heldKeys.delete(event.code)) return;
    dispatchKey(onKeyUp, event);
});

// Release held notes if focus leaves the typing area.
typing.addEventListener("blur", () => {
    for (const event of heldKeys.values()) {
        dispatchKey(onKeyUp, new KeyboardEvent("keyup", {
            key: event.key,
            code: event.code
        }));
    }
    heldKeys.clear();
});
window.addEventListener("blur", () => typing.blur());
