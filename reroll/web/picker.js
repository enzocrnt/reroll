/* The dialog for choosing a day, range, several days, month or year. */

import { $, MONTHS, SHORT_MONTHS, app, closeOnOutsideClick, el, files, fillSelect, icon, on } from './common.js';
import { drawMonth } from './month.js';
import { daysIn, startOf } from './periods.js';

let kind = 'day';
let chosen = [];        // The dates chosen so far.
let shown = '';         // The month on screen, or the year when choosing a month.
let finish = null;

const TITLES = {
    day: ['Choose a day', ''],
    range: ['Choose a range', 'Select the first day, then the last day.'],
    days: ['Choose several days', 'Select each day you want. Select it again to remove it.'],
    month: ['Choose a month', ''],
    year: ['Choose a year', ''],
};

/** Ask for a period of this kind. Resolves to null when the user cancels. */
export function choosePeriod(newKind, current) {
    kind = newKind;
    const dates = daysIn(current, app.calendar);
    const nearest = dates.at(-1) || Object.keys(app.calendar).at(-1);
    chosen = current.kind === kind ? [...current.days] : [];
    shown = (chosen[0] || nearest).slice(0, 7);
    [$('pickerTitle').textContent, $('pickerHelp').textContent] = TITLES[kind];
    $('pickerHelp').hidden = !TITLES[kind][1];
    draw();
    $('picker').showModal();
    return new Promise(resolve => { finish = resolve; });
}

function result() {
    if (kind === 'range') return chosen.length ? { kind, days: [chosen[0], chosen.at(-1)] } : null;
    return chosen.length ? { kind, days: [...chosen].sort() } : null;
}

function done(period) {
    const resolve = finish;
    finish = null;
    $('picker').close();
    resolve?.(period);
}

function draw(focusDay = null) {
    const body = $('pickerBody');
    if (kind === 'month') drawMonths(body);
    else if (kind === 'year') drawYears(body);
    else {
        drawMonth(body, shown, {
            anyDay: kind === 'range',
            onMonth: month => { shown = month; draw(); },
            onDay: selectDay,
            stateOf: day => {
                if (chosen.includes(day)) return 'selected';
                return kind === 'range' && chosen.length === 2 && day > chosen[0] && day < chosen[1] ? 'between' : '';
            },
        });
    }
    if (focusDay) body.querySelector(`[data-day="${focusDay}"]`)?.focus();
    const many = kind === 'range' || kind === 'days';
    $('pickerUse').hidden = !many;
    const period = result();
    const days = many && period ? daysIn(period, app.calendar) : [];
    const total = days.reduce((sum, day) => sum + app.calendar[day], 0);
    $('pickerUse').disabled = !total;
    $('pickerTotal').textContent = many && period
        ? `${files(total)} from ${days.length} ${days.length === 1 ? 'day' : 'days'}` : '';
}

function selectDay(day) {
    if (kind === 'day') {
        done({ kind, days: [day] });
        return;
    }
    if (kind === 'range') chosen = chosen.length === 1 ? [chosen[0], day].sort() : [day];
    else chosen = chosen.includes(day) ? chosen.filter(value => value !== day) : [...chosen, day];
    draw(day);
}

function tally(length) {
    const totals = {};
    for (const [day, count] of Object.entries(app.calendar)) {
        const name = day.slice(0, length);
        totals[name] = (totals[name] || 0) + count;
    }
    return totals;
}

function choice(name, total, selected, period) {
    return el('button', { type: 'button', className: `choice ${selected ? 'selected' : ''}`, disabled: !total, 'aria-pressed': Boolean(selected),
        onclick: () => done(period) }, el('b', {}, name), el('span', { className: 'muted small' }, total ? files(total) : 'No files'));
}

function drawMonths(body) {
    const totals = tally(7);
    const year = shown.slice(0, 4);
    const years = Object.keys(tally(4));
    const select = el('select', { 'aria-label': 'Year' });
    fillSelect(select, years.map(value => [value, value]), year);
    const go = value => { shown = `${value}-01`; draw(); };
    select.onchange = () => go(select.value);
    const arrow = (name, symbol, target) => el('button', { type: 'button', className: 'button square', 'aria-label': name,
        disabled: !target, onclick: () => go(target) }, icon(symbol));
    body.replaceChildren(
        el('div', { className: 'month-header' }, arrow('Previous year', 'left', years.findLast(value => value < year)), select,
            arrow('Next year', 'right', years.find(value => value > year))),
        el('div', { className: 'choices' }, ...MONTHS.map((name, index) => {
            const month = `${year}-${String(index + 1).padStart(2, '0')}`;
            return choice(SHORT_MONTHS[index], totals[month], chosen[0]?.startsWith(month), startOf('month', `${month}-01`));
        })));
}

function drawYears(body) {
    body.replaceChildren(el('div', { className: 'choices' }, ...Object.entries(tally(4)).reverse().map(([year, total]) =>
        choice(year, total, chosen[0]?.startsWith(year), startOf('year', `${year}-01-01`)))));
}

on('pickerUse', 'click', () => done(result()));
on('pickerCancel', 'click', () => done(null));
$('picker').addEventListener('close', () => done(null));
closeOnOutsideClick($('picker'));

