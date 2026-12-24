// Your creative layer. SunVox notes: C4 = 49; velocity 1–129.
// Omit duration (or set it to null) to hold a note until release.
const activeNotes = new Map();

function onKeyDown(event) {
    if (event.repeat || event.ctrlKey || event.altKey || event.metaKey) return;
    if (event.key.length !== 1 && event.key !== "Enter") return;

    if (musicalTyping.enabled) return playMusicalKey(event);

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

// Optional musical typing preset. Set this to true to try it.
// Name a pad module "Pad" in your SunVox project, or change padModule.
const musicalTyping = {
    enabled: false,
    padModule: "Pad",
    scale: [49, 51, 52, 56, 58, 61, 63, 64],
    chords: [[37, 44, 51], [40, 47, 54], [33, 40, 47], [35, 42, 49]],
    chordIndex: 0,
    noteIndex: 0,
    lastPad: -Infinity
};

function playMusicalKey(event) {
    const settings = musicalTyping;
    if (event.code === "Space") {
        const now = performance.now();
        if (now - settings.lastPad < 600) return;
        settings.lastPad = now;
        const chord = settings.chords[settings.chordIndex++ % settings.chords.length];

        // The pad instrument's own release envelope supplies the overlap.
        return Promise.all(chord.map(note => playInstrument({
            module: settings.padModule,
            note,
            velocity: 55,
            duration: 2.5
        })));
    }

    const module = Number(document.querySelector("#instrument").value);
    const note = settings.scale[settings.noteIndex++ % settings.scale.length];
    return playInstrument({
        module,
        note,
        velocity: 75 + Math.floor(Math.random() * 20),
        duration: 0.18
    });
}
