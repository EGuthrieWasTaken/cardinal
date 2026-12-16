"""Task 4.1: the widget module contract and readout targets, with a test widget."""

from conftest import open_lesson

HOST = "/web/js/widget-host.js"
BASE = "/tests/browser/widgets/"


def test_widget_contract_mount_readout_and_destroy(new_page, site):
    page = new_page()
    open_lesson(page, site)
    result = page.evaluate(
        """async ([host, base]) => {
          const { loadWidget, mountWidget } = await import(host);
          const mod = await loadWidget('test-widget', base);
          const el = document.createElement('div');
          document.body.append(el);
          const readouts = [];
          const handle = await mountWidget(el, { name: 'test-widget', params: { n: 6 } },
            { base, onReadout: (r) => readouts.push(r) });
          const slider = el.querySelector('#tw-slider');
          slider.value = '9';
          slider.dispatchEvent(new Event('input'));
          const mounted = el.children.length;
          handle.destroy();
          return { keys: ['name', 'schema', 'mount'].map((k) => k in mod), name: mod.name,
                   family: mod.schema.properties.family.enum, readouts, mounted, after: el.children.length };
        }""",
        [HOST, BASE],
    )
    assert result["keys"] == [True, True, True] and result["name"] == "test-widget"
    assert result["family"] == ["normal", "t"]
    assert result["readouts"] == [{"value": 6, "leverage": 0.6}, {"value": 9, "leverage": 0.9}]
    assert result["mounted"] == 1 and result["after"] == 0


def test_defaults_come_from_the_schema_when_params_are_missing(new_page, site):
    page = new_page()
    open_lesson(page, site)
    first = page.evaluate(
        """async ([host, base]) => {
          const { mountWidget } = await import(host);
          const el = document.createElement('div');
          let got = null;
          await mountWidget(el, { name: 'test-widget' }, { base, onReadout: (r) => (got = r) });
          return got;
        }""",
        [HOST, BASE],
    )
    assert first == {"value": 3, "leverage": 0.3}  # the widget's own fallback when `n` is unset


def test_a_widget_that_cannot_load_degrades_in_place(new_page, site):
    page = new_page()
    open_lesson(page, site)
    result = page.evaluate(
        """async ([host, base]) => {
          const { mountWidget } = await import(host);
          const el = document.createElement('div');
          let err = null;
          await mountWidget(el, { name: 'no-such-widget' }, { base, onError: (e) => (err = String(e)) });
          return { text: el.textContent, err: !!err };
        }""",
        [HOST, BASE],
    )
    assert "could not load" in result["text"] and result["err"]


def test_widgets_cannot_load_from_another_origin(new_page, site):
    page = new_page()
    open_lesson(page, site)
    message = page.evaluate(
        """async (host) => {
          const { loadWidget } = await import(host);
          try { await loadWidget('x', 'https://example.invalid/widgets/'); return 'loaded'; }
          catch (e) { return String(e.message); }
        }""",
        HOST,
    )
    assert "app origin" in message
