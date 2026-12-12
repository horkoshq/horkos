/*
 * Draws the docs site's ```mermaid diagrams with Mermaid served from this site, never a CDN.
 *
 * Why not the theme's Mermaid support: Zensical, like Material for MkDocs, draws `pre.mermaid` and
 * fetches https://unpkg.com/mermaid@12/dist/mermaid.min.js for it unless window.mermaid is set,
 * then initializes Mermaid with its own theme and draws into a closed shadow root
 * (https://zensical.org/docs/authoring/diagrams/; zensical/ui, components/content/mermaid). That
 * allows no token colours, no labelling and no redraw, and a failed local load would fall back to
 * the CDN. So mkdocs.yml turns ```mermaid into <div class="horkos-diagram">, which the theme
 * ignores, and this script draws it.
 *
 * - Mermaid is the single-file build scripts/copy-docs-vendor.py copies into ../vendor/mermaid/,
 *   loaded only on pages with a diagram.
 * - Colours and font come from the design tokens on <html>, read when drawing, through the "base"
 *   theme, the only one that takes themeVariables (https://mermaid.js.org/config/theming.html).
 *   Its colour parser takes hex, which the tokens hold. The size is the text's own.
 * - docs/overrides/main.html sets the tokens' data-theme on <html> from the theme's
 *   data-md-color-scheme on <body> and the contrast preference. Diagrams are drawn again when it
 *   changes, and on each page instant navigation shows (the theme's document$).
 * - securityLevel "strict" encodes HTML in labels and turns off clicks
 *   (https://mermaid.js.org/config/usage.html). Nothing is animated.
 * - Mermaid writes accTitle and accDescr into the SVG's <title> and <desc>
 *   (https://mermaid.js.org/config/accessibility.html). The SVG becomes role="img" labelled by
 *   them, so screen readers read those instead of every label, and stays out of the tab order.
 */
(() => {
  const SELECTOR = ".horkos-diagram";
  const MERMAID = new URL("../vendor/mermaid/mermaid.tiny.js", document.currentScript.src).href;
  const sources = new WeakMap();
  let loading = null;
  let drawn = 0;

  function loadMermaid() {
    loading ??= new Promise((resolve, reject) => {
      const script = Object.assign(document.createElement("script"), { src: MERMAID });
      script.onload = () => resolve(window.mermaid);
      script.onerror = () => reject(new Error(`Couldn't load ${MERMAID}`));
      document.head.appendChild(script);
    });
    return loading;
  }

  function settings(sample) {
    const style = getComputedStyle(document.documentElement);
    const token = (name) => style.getPropertyValue(`--${name}`).trim();
    const font = token("font-sans");
    const size = getComputedStyle(sample).fontSize;
    const text = token("text-primary");
    const node = token("bg-raised");
    const border = token("border-control");
    const line = token("border-strong");
    const [highlight, highlightBorder] = [token("accent-bg-subtle"), token("accent-border")];
    return {
      startOnLoad: false,
      securityLevel: "strict",
      theme: "base",
      fontFamily: font,
      sequence: {
        actorFontFamily: font,
        messageFontFamily: font,
        noteFontFamily: font,
        actorFontSize: size,
        messageFontSize: size,
        noteFontSize: size,
      },
      themeVariables: {
        darkMode: /dark$/.test(document.documentElement.dataset.theme || ""),
        background: token("bg-surface"),
        fontFamily: font,
        fontSize: size,
        textColor: text,
        primaryColor: node,
        primaryTextColor: text,
        primaryBorderColor: border,
        secondaryColor: token("bg-sunken"),
        mainBkg: node,
        nodeBorder: border,
        lineColor: line,
        clusterBkg: token("bg-sunken"),
        clusterBorder: border,
        edgeLabelBackground: token("bg-surface"),
        actorBkg: node,
        actorBorder: border,
        actorTextColor: text,
        actorLineColor: line,
        signalColor: text,
        signalTextColor: text,
        labelBoxBkgColor: token("bg-sunken"),
        labelBoxBorderColor: border,
        labelTextColor: text,
        loopTextColor: text,
        noteBkgColor: highlight,
        noteBorderColor: highlightBorder,
        noteTextColor: text,
        activationBkgColor: highlight,
        activationBorderColor: highlightBorder,
        sequenceNumberColor: token("on-accent"),
      },
    };
  }

  function label(svg) {
    svg.setAttribute("role", "img");
    svg.removeAttribute("aria-roledescription");
    svg.setAttribute("focusable", "false");
    const parts = { title: "aria-labelledby", desc: "aria-describedby" };
    for (const [tag, attribute] of Object.entries(parts)) {
      const element = svg.querySelector(`:scope > ${tag}`);
      if (element && !svg.hasAttribute(attribute)) {
        element.id ||= `${svg.id}-${tag}`;
        svg.setAttribute(attribute, element.id);
      }
    }
  }

  async function drawAll() {
    const diagrams = [...document.querySelectorAll(SELECTOR)];
    if (diagrams.length === 0) return;
    for (const diagram of diagrams) {
      if (!sources.has(diagram)) sources.set(diagram, diagram.textContent);
    }
    try {
      const mermaid = await loadMermaid();
      await document.fonts.ready;
      mermaid.initialize(settings(diagrams[0]));
      for (const diagram of diagrams) {
        drawn += 1;
        const { svg } = await mermaid.render(`horkos-diagram-${drawn}`, sources.get(diagram));
        // Mermaid's own SVG, from this site's Markdown, cleaned by DOMPurify under "strict".
        diagram.innerHTML = svg;
        label(diagram.querySelector("svg"));
        diagram.dataset.state = "drawn";
      }
    } catch (error) {
      for (const diagram of diagrams) {
        if (diagram.dataset.state !== "drawn") diagram.dataset.state = "failed";
      }
      console.error("Couldn't draw a diagram:", error);
    }
  }

  new MutationObserver(drawAll).observe(document.documentElement, {
    attributes: true,
    attributeFilter: ["data-theme"],
  });
  if (window.document$) window.document$.subscribe(drawAll);
  else drawAll();
})();
