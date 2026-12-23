// DOM references
const statusEl = document.querySelector("#status");
const typing = document.querySelector("#typing");
const instrument = document.querySelector("#instrument");

// Send a musical event to the SunVox backend.
// Notes use SunVox numbering; duration is in seconds.
async function playInstrument(module, note = 49, velocity = 100, duration = 0.15) {
    const response = await fetch("/play", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ module, note, velocity, duration })
    });

    if (!response.ok) {
        throw Error(await response.text());
    }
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
typing.addEventListener("keydown", e => {
    try {
        Promise.resolve(onKey(e)).catch(err => {
            statusEl.textContent = err.message;
        });
    } catch (err) {
        statusEl.textContent = err.message;
    }
});
