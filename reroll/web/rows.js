/* Arranges photos in full rows, each in its own shape. */

const total = list => list.reduce((sum, value) => sum + value, 0);

/** Split the shapes into `count` rows of similar length, keeping their order. Returns [start, end] pairs. */
function split(ratios, count) {
    const before = [0];
    for (const ratio of ratios) before.push(before.at(-1) + ratio);
    const target = before.at(-1) / count;
    // best[row][end]: the most even way to put the first `end` photos into `row` rows.
    const best = Array.from({ length: count + 1 }, () => []);
    best[0][0] = { cost: 0 };
    for (let row = 1; row <= count; row++) {
        for (let end = row; end <= ratios.length; end++) {
            for (let start = row - 1; start < end; start++) {
                if (!best[row - 1][start]) continue;
                const cost = best[row - 1][start].cost + (before[end] - before[start] - target) ** 2;
                if (!best[row][end] || cost < best[row][end].cost) best[row][end] = { cost, start };
            }
        }
    }
    const rows = [];
    for (let row = count, end = ratios.length; row; row--) {
        const { start } = best[row][end];
        rows.unshift([start, end]);
        end = start;
    }
    return rows;
}

/**
 * Place photos with these width-to-height ratios. With a `height`, they get as large as fits and are centered in it.
 * Without one, rows hold about three photos and the page scrolls. Returns { height, boxes: [{ left, top, width, height }] }.
 */
export function arrange(ratios, width, height, gap) {
    let chosen = null;
    const scrolls = !height;
    const counts = scrolls ? [Math.ceil(ratios.length / 2.6)] : ratios.map((_, index) => index + 1);
    for (const count of counts) {
        const rows = split(ratios, count);
        const heights = rows.map(([start, end]) => (width - gap * (end - start - 1)) / total(ratios.slice(start, end)));
        const gaps = gap * (count - 1);
        const scale = scrolls ? 1 : Math.min(1, (height - gaps) / total(heights));
        if (scale <= 0) continue;
        const area = total(rows.map(([start, end], row) => total(ratios.slice(start, end)) * (heights[row] * scale) ** 2));
        if (!chosen || area > chosen.area) chosen = { area, rows, heights: heights.map(value => value * scale), gaps };
    }
    const used = total(chosen.heights) + chosen.gaps;
    let top = scrolls ? 0 : (height - used) / 2;
    const boxes = [];
    chosen.rows.forEach(([start, end], row) => {
        const tall = chosen.heights[row];
        let left = (width - gap * (end - start - 1) - tall * total(ratios.slice(start, end))) / 2;
        for (const ratio of ratios.slice(start, end)) {
            boxes.push({ left, top, width: ratio * tall, height: tall });
            left += ratio * tall + gap;
        }
        top += tall + gap;
    });
    return { height: used, boxes };
}
