/* A month of days with file counts, shared by the date picker and the Calendar page. */

import { animateMonth } from './motion.js';
import { MONTHS, app, el, files, fillSelect, icon, pad } from './common.js';

/**
 * Draw a month inside `container`. `month` is "2026-11".
 * `page` is for the Calendar page: a large title, and a Posted mark on days that were posted from.
 * `stateOf(day)` returns "selected", "between" or "" and `onDay(day)` runs when a day is chosen.
 */
export function drawMonth(container, month, { stateOf, onDay, onMonth, anyDay = false, page = false }) {
    const days = Object.keys(app.calendar);
    const [year, number] = month.split('-').map(Number);
    const months = [...new Set(days.map(day => day.slice(0, 7)))];
    const years = [...new Set([...months.map(value => value.slice(0, 4)), String(year)])].sort();

    const monthSelect = el('select', { 'aria-label': 'Month' });
    const yearSelect = el('select', { 'aria-label': 'Year' });
    fillSelect(monthSelect, MONTHS.map((name, index) => [pad(index + 1), name]), pad(number));
    fillSelect(yearSelect, years.map(value => [value, value]), String(year));
    monthSelect.onchange = yearSelect.onchange = () => onMonth(`${yearSelect.value}-${monthSelect.value}`);
    const arrow = (direction, name, symbol) => {
        const target = direction > 0 ? months.find(value => value > month) : months.findLast(value => value < month);
        return el('button', { type: 'button', className: 'button square', 'aria-label': name, title: name, disabled: !target,
            onclick: () => onMonth(target) }, icon(symbol));
    };

    const blanks = new Date(year, number - 1, 1).getDay();
    const total = new Date(year, number, 0).getDate();
    const cells = Array.from({ length: total }, (_, index) => {
        const day = `${month}-${pad(index + 1)}`;
        const count = app.calendar[day] || 0;
        const done = page && app.postedDays.has(day);
        const cell = el('button', {
            type: 'button', className: `day ${count ? 'has-files' : ''} ${stateOf(day)}`, disabled: !count && !anyDay,
            'data-day': day, 'aria-pressed': stateOf(day) !== '',
            'aria-label': `${MONTHS[number - 1]} ${index + 1}, ${count ? files(count) : 'no files'}${done ? ', posted' : ''}`,
            onclick: () => onDay(day),
        }, el('span', { className: 'number' }, String(index + 1)), ' ',
        el('span', { className: 'count' }, count ? count.toLocaleString() : ''));
        if (done) cell.append(el('span', { className: 'posted-mark' }, icon('check'), el('span', {}, 'Posted')));
        return cell;
    });
    if (cells.length) cells[0].style.gridColumnStart = blanks + 1;

    const back = arrow(-1, 'Previous month with photos', 'left');
    const forward = arrow(1, 'Next month with photos', 'right');
    const shown = container.dataset.month;
    container.dataset.month = month;
    container.replaceChildren(
        page ? el('div', { className: 'page-head' }, monthSelect, yearSelect, el('span', { className: 'turn' }, back, forward))
            : el('div', { className: 'month-header' }, back, monthSelect, yearSelect, forward),
        el('div', { className: 'month' }, ...['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']
            .map(name => el('span', { className: 'weekday muted' }, name)), ...cells));
    if (shown && shown !== month && container.offsetWidth) animateMonth(container.lastChild, month > shown ? 1 : -1);
}
