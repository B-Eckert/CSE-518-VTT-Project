export function nextTargets(current, hovered, toggle) {
    if (!hovered) return current;
    if (!toggle) return [hovered];
    return current.includes(hovered) ? current.filter(id => id !== hovered) : [...current, hovered];
}

// Delay a single click until a possible second click has been classified.
export function tokenClicks({select, edit, sheet, delay = 350, schedule = setTimeout, cancel = clearTimeout}) {
    let pending;
    function clear() {
        if (pending) cancel(pending.timer);
        pending = undefined;
    }
    function tap(id, shift) {
        if (pending?.id === id) {
            clear();
            (shift ? sheet : edit)(id);
            return;
        }
        if (pending) {
            const previous = pending;
            clear();
            select(previous.id, previous.shift);
        }
        pending = {id, shift, timer:schedule(() => {
            pending = undefined;
            select(id, shift);
        }, delay)};
    }
    return {tap, clear};
}
