// Your creative layer. SunVox notes: C4 = 49; velocity 1–129.
// Omit duration (or set it to null) to hold a note until release.
const activeNotes = new Map();

function onKeyDown(event) {
    if (event.repeat || event.ctrlKey || event.altKey || event.metaKey) return;
    if (event.key.length !== 1 && event.key !== "Enter") return;

    const module = Number(document.querySelector("#instrument").value);
    const voice = playInstrument({ module, note: 49, velocity: 100, duration: null });
    activeNotes.set(event.code, voice);
    return voice;
}

async function onKeyUp(event) {
    const voice = activeNotes.get(event.code);
    if (!voice) return;
    activeNotes.delete(event.code);

    // Wait for note-on to finish, even for very quick taps.
    const { token } = await voice;
    return playInstrument({ action: "release", token });
}
