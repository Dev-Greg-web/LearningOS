"""Cel pliku:
    Odczyt stanu i kafelkow Studio.

Format danych wejściowych:
    Dane sesji i konfiguracji NotebookLM.

Format danych wyjściowych:
    Wyniki operacji NotebookLM.

Klucze używane z `config.json`:
    `visual.notebooklm.*`.
"""

from __future__ import annotations

import re
from typing import Any, Callable


class StudioStateMixin:
    async def _inspect_studio_slide_state(self, page: Any) -> dict[str, Any]:
        """Sprawdza w prawej części ekranu (Studio), czy trwa generowanie, widać kafelki, slajdy lub gotowy wpis."""
        return await page.evaluate(
            """() => {
                const rightThreshold = window.innerWidth * 0.45;
                const genRe = /Generating Slide Deck|Looking through sources|Generowanie/i;
                const tileExact = new Set([
                    'audio overview', 'video overview', 'mind map', 'reports',
                    'flashcards', 'quiz', 'infographic', 'slide deck', 'data table',
                    'prezentacja', 'tabela danych', 'mapa myśli', 'raporty', 'fiszki',
                    'add note', 'dodaj notatkę'
                ]);
                const ignoreLabels = [
                    'studio output will be saved here',
                    'generating', 'looking through sources', 'generowanie',
                    'try it', 'close', 'studio', 'customize'
                ];

                let isGenerating = false;
                let creationTilesVisible = false;
                let gridBottom = 0;

                const allEls = Array.from(document.querySelectorAll('*'));
                for (const el of allEls) {
                    if (el.closest('[role="tooltip"]')) continue;
                    const rect = el.getBoundingClientRect();
                    if (rect.width <= 0 || rect.height <= 0 || rect.x < rightThreshold) continue;
                    const style = window.getComputedStyle(el);
                    if (style.visibility === 'hidden' || style.display === 'none') continue;

                    const txt = (el.innerText || el.textContent || '').trim();
                    const lower = txt.toLowerCase();
                    if (txt && txt.length <= 160 && genRe.test(txt)) {
                        isGenerating = true;
                    }
                    if ((lower === 'audio overview' || lower === 'slide deck' || lower === 'prezentacja') && rect.bottom < window.innerHeight * 0.75) {
                        creationTilesVisible = true;
                    }
                    if (tileExact.has(lower) && rect.bottom > gridBottom && rect.bottom < window.innerHeight * 0.75) {
                        gridBottom = rect.bottom;
                    }
                }

                let slideCount = 0;
                const mediaEls = Array.from(document.querySelectorAll('img, canvas'));
                for (const m of mediaEls) {
                    const rect = m.getBoundingClientRect();
                    if (rect.x < rightThreshold || rect.width < 180 || rect.height < 90) continue;
                    const style = window.getComputedStyle(m);
                    if (style.visibility === 'hidden' || style.display === 'none') continue;
                    slideCount += 1;
                }

                let readyCoords = null;
                if (!isGenerating) {
                    const candidates = Array.from(
                        document.querySelectorAll(
                            '[data-testid*="artifact" i], [class*="artifact" i], [class*="studio-output" i], mat-card, [role="listitem"], [role="button"], div'
                        )
                    );
                    for (const el of candidates) {
                        if (el.closest('[role="tooltip"]')) continue;
                        const rect = el.getBoundingClientRect();
                        if (rect.x < rightThreshold || rect.width < 120 || rect.height < 36 || rect.height > 220) continue;
                        const isExplicitArtifact = el.matches('[data-testid*="artifact" i], [class*="artifact" i]');
                        if (!isExplicitArtifact && gridBottom > 0 && rect.top < gridBottom + 8) continue;

                        const style = window.getComputedStyle(el);
                        if (style.visibility === 'hidden' || style.display === 'none' || style.cursor === 'auto' && !isExplicitArtifact && !el.closest('button, [role="button"]')) {
                            if (!isExplicitArtifact && el.tagName === 'DIV' && !el.querySelector('mat-icon')) continue;
                        }

                        const rawText = (el.innerText || '').trim();
                        if (!rawText || rawText.length < 3 || rawText.length > 260) continue;
                        const lower = rawText.toLowerCase();
                        if (tileExact.has(lower)) continue;
                        if (ignoreLabels.some(ig => lower.includes(ig))) continue;
                        if (genRe.test(rawText)) continue;

                        const hasPresentationCue =
                            lower.includes('sources ·') ||
                            lower.includes('źród') ||
                            lower.includes('slide') ||
                            lower.includes('deck') ||
                            lower.includes('prezentacj') ||
                            Boolean(el.querySelector('mat-icon')) ||
                            isExplicitArtifact;
                        if (!hasPresentationCue) continue;

                        readyCoords = {
                            x: Math.round(rect.left + rect.width * 0.40),
                            y: Math.round(rect.top + rect.height / 2),
                            label: rawText.split('\\n')[0].trim().slice(0, 80)
                        };
                        break;
                    }
                }

                return {
                    is_generating: isGenerating,
                    creation_tiles_visible: creationTilesVisible,
                    visible_slide_count: slideCount,
                    ready_artifact_coords: readyCoords
                };
            }"""
        )

    async def _find_visible_slide_deck_coords(self, page: Any) -> dict[str, Any] | None:
        """Znajduje widoczny kafelek Slide Deck/Prezentacja w prawej połowie ekranu, ignorując ukryte tooltipy."""
        return await page.evaluate(
            """() => {
                const targets = ['slide deck', 'prezentacja'];
                const all = Array.from(document.querySelectorAll('*'));
                const matches = [];
                for (const el of all) {
                    if (el.closest('[role="tooltip"]')) continue;
                    const txt = (el.innerText || el.textContent || '').trim().toLowerCase();
                    if (!targets.includes(txt)) continue;
                    const rect = el.getBoundingClientRect();
                    if (!(rect.width > 0 && rect.height > 0 && rect.x > window.innerWidth * 0.5)) continue;
                    const style = window.getComputedStyle(el);
                    if (style.visibility === 'hidden' || style.display === 'none' || style.opacity === '0') continue;
                    const hasSmallerMatch = Array.from(el.querySelectorAll('*')).some(child => {
                        const ct = (child.innerText || child.textContent || '').trim().toLowerCase();
                        return targets.includes(ct);
                    });
                    if (hasSmallerMatch) continue;
                    matches.push({ el, rect });
                }
                const picked = matches[0];
                if (!picked) return null;
                picked.el.scrollIntoView({ block: 'center', inline: 'center' });
                const finalRect = picked.el.getBoundingClientRect();
                const container = picked.el.closest('mat-card, .studio-card, [class*="card"], [class*="tile"], [role="listitem"]') || picked.el.parentElement || picked.el;
                let editCoords = null;
                const explicitBtn = container.querySelector(
                    'button[aria-label*="Customize" i], ' +
                    'button[mattooltip*="Customize" i], ' +
                    'button[aria-label*="Edit" i], ' +
                    'button[mattooltip*="Edit" i], ' +
                    'button[aria-label*="Edytuj" i], ' +
                    'button[aria-label*="Dostosuj" i]'
                );
                let editBtn = explicitBtn;
                if (!editBtn) {
                    const iconButtons = Array.from(container.querySelectorAll('button, [role="button"]'));
                    editBtn = iconButtons.find(btn => {
                        if (btn === picked.el || btn.contains(picked.el)) return false;
                        const br = btn.getBoundingClientRect();
                        if (br.width <= 0 || br.height <= 0 || br.width > 56 || br.height > 56) return false;
                        const iconTxt = (btn.innerText || btn.textContent || '').trim().toLowerCase();
                        return iconTxt === 'edit' || iconTxt === 'tune' || iconTxt === 'create' || !!btn.querySelector('svg, mat-icon');
                    }) || null;
                }
                if (editBtn) {
                    const er = editBtn.getBoundingClientRect();
                    if (er.width > 0 && er.height > 0 && editBtn !== picked.el) {
                        editCoords = { x: Math.round(er.left + er.width / 2), y: Math.round(er.top + er.height / 2) };
                    }
                }
                return {
                    x: Math.round(finalRect.left + finalRect.width / 2),
                    y: Math.round(finalRect.top + finalRect.height / 2),
                    editCoords,
                    outerHTML: (container.outerHTML || '').slice(0, 300)
                };
            }"""
        )
