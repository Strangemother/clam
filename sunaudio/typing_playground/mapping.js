// Your creative layer. SunVox notes: C4 = 49; velocity 1–129; duration in seconds.
// event is the original KeyboardEvent. Return a promise if desired.
function onKey(event) {
    if (event.repeat || event.ctrlKey || event.altKey || event.metaKey) return;
    if (event.key.length !== 1 && event.key !== "Enter") return;
    const module = Number(document.querySelector("#instrument").value);
    return playInstrument({ module, note: 49, velocity: 100, duration: 0.15 });
}
