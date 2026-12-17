"""Unit tests for pure layout math."""

from __future__ import annotations

import pytest

from pdfhero.core.layout import (
    CURRENT_PAGE_ANCHOR,
    MAX_ZOOM,
    MIN_ZOOM,
    PAD_X,
    PAD_Y,
    build_layout,
    clamp,
    fit_page_zoom,
    fit_width_zoom,
    next_zoom_step,
    render_scale,
    rotated_size,
    thumbnail_scale,
)

A4 = (595.0, 842.0)


def test_clamp_and_rotated_size():
    assert clamp(5, 0, 10) == 5
    assert clamp(-1, 0, 10) == 0
    assert clamp(11, 0, 10) == 10
    assert rotated_size(100, 200, 0) == (100, 200)
    assert rotated_size(100, 200, 90) == (200, 100)
    assert rotated_size(100, 200, 180) == (100, 200)
    assert rotated_size(100, 200, 270) == (200, 100)
    assert rotated_size(100, 200, -90) == (200, 100)


def test_fit_width_uses_widest_page():
    sizes = [A4, (842.0, 595.0)]
    zoom = fit_width_zoom(sizes, 0, 1000.0)
    assert zoom == pytest.approx((1000.0 - 2 * PAD_X) / 842.0)
    # Rotating swaps which page is widest.
    zoom90 = fit_width_zoom(sizes, 90, 1000.0)
    assert zoom90 == pytest.approx((1000.0 - 2 * PAD_X) / 842.0)


def test_fit_width_clamps_to_limits():
    assert fit_width_zoom([A4], 0, 50.0) == MIN_ZOOM
    assert fit_width_zoom([A4], 0, 50000.0) == MAX_ZOOM
    assert fit_width_zoom([], 0, 800.0) == 1.0


def test_fit_page():
    zoom = fit_page_zoom(A4, 0, 1000.0, 800.0)
    assert zoom == pytest.approx(min((1000 - 56) / 595, (800 - 52) / 842))
    zoom_l = fit_page_zoom(A4, 90, 1000.0, 800.0)
    assert zoom_l == pytest.approx(min((1000 - 56) / 842, (800 - 52) / 595))


def test_next_zoom_step():
    assert next_zoom_step(1.0, +1) == 1.1
    assert next_zoom_step(0.99, +1) == 1.0
    assert next_zoom_step(1.0, -1) == 0.9
    assert next_zoom_step(6.0, +1) == MAX_ZOOM
    assert next_zoom_step(0.25, -1) == MIN_ZOOM


def test_render_scale_bounds():
    assert render_scale(1.0, 1.0, 595, 842) == pytest.approx(1.0)
    assert render_scale(1.0, 2.0, 595, 842) == pytest.approx(2.0)
    big = render_scale(6.0, 2.0, 595, 842)
    assert 595 * big <= 4096 + 1e-6
    tiny = render_scale(0.25, 1.0, 595, 842)
    assert tiny == pytest.approx(0.25)
    # DPR below 1 is treated like 1 so text never gets blurrier than 1x.
    assert render_scale(1.0, 0.5, 595, 842) == pytest.approx(1.0)
    # Pixel budget for huge pages
    s = render_scale(2.0, 2.0, 5000, 5000)
    assert (5000 * s) * (5000 * s) <= 14_000_000 + 1e-3


def test_thumbnail_scale():
    s = thumbnail_scale(595.0, 1.5, 168.0)
    assert s == pytest.approx(252.0 / 595.0)
    assert 595 * thumbnail_scale(595.0, 10.0) <= 480


def test_build_layout_basic_positions():
    sizes = [A4, A4, A4]
    layout = build_layout(sizes, 1.0, 0, 900.0, 600.0)
    assert layout.content_width == 900.0
    assert layout.pages[0].x == pytest.approx((900 - 595) / 2)
    assert layout.pages[0].y == pytest.approx(PAD_Y)
    assert layout.pages[1].y == pytest.approx(PAD_Y + 842 + layout.spacing)
    # Every slot includes the gap below it, the last one too.
    assert layout.content_height == pytest.approx(PAD_Y * 2 + 3 * (842 + layout.spacing))
    assert layout.slot_height(0) == pytest.approx(842 + layout.spacing)


def test_build_layout_rotation_swaps_dimensions():
    layout0 = build_layout([A4], 1.0, 0, 900.0, 600.0)
    layout90 = build_layout([A4], 1.0, 90, 900.0, 600.0)
    assert (layout0.pages[0].width, layout0.pages[0].height) == pytest.approx((595, 842))
    assert (layout90.pages[0].width, layout90.pages[0].height) == pytest.approx((842, 595))


def test_build_layout_grows_content_when_wider_than_viewport():
    layout = build_layout([A4], 2.0, 0, 900.0, 600.0)
    assert layout.pages[0].width == pytest.approx(1190.0)
    assert layout.content_width == pytest.approx(1190.0 + 2 * PAD_X)
    assert layout.pages[0].x == pytest.approx(PAD_X)


def test_page_at_and_round_trip_anchor():
    sizes = [A4, A4, (842.0, 595.0)]
    layout = build_layout(sizes, 1.0, 0, 900.0, 600.0)
    assert layout.page_at(0.0) == 0
    # Anchor line (35% of viewport) sits inside page 0 until scroll > 842 - 210 + spacing
    second_top = layout.pages[1].y
    threshold = second_top - 600 * CURRENT_PAGE_ANCHOR
    assert layout.page_at(threshold - 1) == 0
    assert layout.page_at(threshold + 1) == 1
    for scroll in (0.0, 300.0, 1000.0, layout.max_scroll(), 12345.0):
        idx, frac = layout.anchor(scroll)
        back = layout.scroll_for_anchor(idx, frac)
        expected = clamp(scroll, 0.0, layout.max_scroll())
        assert back == pytest.approx(expected, abs=1e-6)


def test_scroll_to_page_centres_short_pages_and_tops_tall_pages():
    layout = build_layout([A4], 1.0, 0, 900.0, 1000.0)
    # Page 842 tall fits in 1000 viewport -> centred
    assert layout.scroll_to_page(0) == pytest.approx(0.0)  # clamped at top
    tall = build_layout([A4], 1.5, 0, 900.0, 600.0)
    assert tall.scroll_to_page(0) == pytest.approx(0.0)
    # Match inside page 0 at y=300px -> offset puts it ~30% down the viewport
    # A match at y=300px ends up 30% down the viewport (180px below the top)
    assert tall.scroll_to_page(0, page_y_px=300.0) == pytest.approx(PAD_Y + 300.0 - 180.0)
    # A match near the top keeps the page's top padding visible
    assert tall.scroll_to_page(0, page_y_px=100.0) == pytest.approx(0.0)
    two = build_layout([A4, A4], 1.5, 0, 900.0, 600.0)
    off2 = two.scroll_to_page(1, page_y_px=500.0)
    assert off2 == pytest.approx(two.pages[1].y + 500.0 - 600.0 * 0.3)


def test_visible_range():
    layout = build_layout([A4, A4, A4], 1.0, 0, 900.0, 600.0)
    assert layout.visible_range(0.0) == (0, 0)
    assert layout.visible_range(0.0, overscan=0.2) == (0, 0)
    assert layout.visible_range(0.0, overscan=0.5) == (0, 1)
    assert layout.visible_range(layout.pages[1].y + 5) == (1, 1)
    # Straddling pages 0 and 1
    assert layout.visible_range(layout.pages[1].y - 100) == (0, 1)
    # Near the end
    max_scroll = layout.max_scroll()
    assert layout.visible_range(max_scroll) == (2, 2)
    assert layout.visible_range(1200) == (1, 2)
    assert layout.visible_range(1144) == (1, 1)
    # Overscan pulls in neighbours
    assert layout.visible_range(layout.pages[1].y + 5, overscan=0.9) == (0, 2)


def test_visible_range_empty_document():
    layout = build_layout([], 1.0, 0, 900.0, 600.0)
    assert layout.visible_range(0.0) == (0, -1)
    assert layout.visible_pages(0.0) == []
    assert layout.page_at(0.0) == 0
    assert layout.scroll_to_page(0) == 0.0


def test_doclayout_caches_page_tops_for_fast_hit_testing():
    layout = build_layout([A4, A4, A4], 1.0, 0, 900.0, 600.0)
    assert layout.tops == tuple(p.y for p in layout.pages)
    assert layout.page_tops is layout.tops
    # Hit-testing on a large document stays cheap and correct.
    big = build_layout([A4] * 20000, 1.0, 0, 900.0, 600.0)
    assert len(big.tops) == 20000
    index = 12345
    offset = big.scroll_to_page(index, 600.0)
    assert big.page_at(offset, 600.0) == index
    assert big.visible_range(offset, 600.0)[0] >= index - 1


def test_visible_pages_list_and_page_clamping():
    layout = build_layout([A4, A4], 1.0, 0, 900.0, 600.0)
    assert layout.visible_pages(0.0) == [0]
    assert layout.page(99).index == 1
    assert layout.page(-5).index == 0
