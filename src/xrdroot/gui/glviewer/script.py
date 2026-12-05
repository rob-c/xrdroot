"""The 3-D viewer's page: plotly.js drawing the scene, and the script that keeps it.

The page holds the whole scene - every piece's points, triangles and edges - and
draws from it whatever the viewer's settings say: ROOT's three styles (filled,
filled with outlines, wireframe), the camera, the background, the guides, a clip
plane or box, and beyond ROOT's viewer the pieces hidden or isolated, the scene
pulled apart (exploded), everything made more transparent, and a depth below which
nothing is shown. Pieces of one colour and opacity are drawn as one mesh, so a
detector of thousands of placements is a few dozen meshes to the GPU.

The page speaks to Python through the console: each event is one line, ``xrd:``
and a JSON object, which the Qt page hears. Python speaks to it by calling the
``xrd`` object's functions. The keys are ROOT's: ``r`` filled, ``t`` outlined,
``w`` wireframe, ``e`` dark or light, ``+``/``-`` (``j``/``k``) nearer and further,
the arrows to move, and ``Home`` to put the camera back.
"""

from __future__ import annotations

__all__ = ["PAGE", "SCRIPT"]

#: The page, which loads plotly.js, then the viewer's script, then the first scene, all from
#: the files beside it.
PAGE = """<!doctype html>
<html><head><meta charset="utf-8">
<style>
html, body { margin: 0; height: 100%; overflow: hidden; background: #ffffff;
             font: 12px -apple-system, "Segoe UI", Helvetica, Arial, sans-serif; }
#plot { position: absolute; inset: 0; }
#status { position: absolute; left: 8px; bottom: 6px; padding: 3px 7px; border-radius: 3px;
          background: rgba(20, 20, 20, 0.7); color: #fff; pointer-events: none; display: none;
          max-width: 90%; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
</style>
<script src="plotly.min.js"></script>
</head><body>
<div id="plot" tabindex="0"></div><div id="status"></div>
<script src="viewer.js"></script>
<script src="scene.js"></script>
</body></html>
"""

#: The viewer's script: the ``xrd`` object the page and Python both drive.
SCRIPT = """
(function () {
  "use strict";
  const xrd = {ready: false, picture: null, pictures: {}, drawn: 0};
  window.xrd = xrd;
  const state = {
    style: 0, background: "#ffffff", foreground: "#000000", axes: 0, reference: null,
    clip: {type: 0, data: [1, 0, 0, 0, 0, 0]}, explode: 0, opacity: 1, depth: 1e9,
    hidden: new Set(), picked: -1, rotating: false, spin: 0.02,
  };
  let scene = {pieces: [], lo: [-1, -1, -1], hi: [1, 1, 1], centre: [0, 0, 0]};
  let pending = null, meshes = [], plot = null, spinner = null;

  function post(event, detail) {
    console.log("xrd:" + JSON.stringify(Object.assign({event: event}, detail || {})));
  }

  function decode(text, Kind) {
    const raw = atob(text), bytes = new Uint8Array(raw.length);
    for (let n = 0; n < raw.length; n++) bytes[n] = raw.charCodeAt(n);
    return new Kind(bytes.buffer);
  }

  function shown(piece) {
    return !state.hidden.has(piece.id) && piece.depth <= state.depth;
  }

  function shift(piece) {
    return [0, 1, 2].map(a => (piece.centre[a] - scene.centre[a]) * state.explode);
  }

  // ROOT's clip plane cuts away the side its normal points to; its box, what is inside it.
  function kept(x, y, z) {
    const d = state.clip.data;
    if (state.clip.type === 1) return d[0] * x + d[1] * y + d[2] * z + d[3] <= 0;
    if (state.clip.type === 2) {
      return Math.abs(x - d[0]) > d[3] / 2 || Math.abs(y - d[1]) > d[4] / 2 ||
             Math.abs(z - d[2]) > d[5] / 2;
    }
    return true;
  }

  function addSurface(group, piece) {
    const s = shift(piece), p = piece.points, t = piece.tris, base = group.x.length;
    group.starts.push(base);
    group.ids.push(piece.id);
    for (let n = 0; n < p.length; n += 3) {
      group.x.push(p[n] + s[0]); group.y.push(p[n + 1] + s[1]); group.z.push(p[n + 2] + s[2]);
    }
    for (let n = 0; n < t.length; n += 3) {
      const a = 3 * t[n], b = 3 * t[n + 1], c = 3 * t[n + 2];
      const x = (p[a] + p[b] + p[c]) / 3 + s[0], y = (p[a + 1] + p[b + 1] + p[c + 1]) / 3 + s[1];
      const z = (p[a + 2] + p[b + 2] + p[c + 2]) / 3 + s[2];
      if (kept(x, y, z)) {
        group.i.push(base + t[n]); group.j.push(base + t[n + 1]); group.k.push(base + t[n + 2]);
      }
    }
  }

  function addEdges(group, piece) {
    const s = shift(piece), p = piece.points, e = piece.lines;
    for (let n = 0; n < e.length; n += 2) {
      const a = 3 * e[n], b = 3 * e[n + 1];
      if (!kept((p[a] + p[b]) / 2 + s[0], (p[a + 1] + p[b + 1]) / 2 + s[1],
                (p[a + 2] + p[b + 2]) / 2 + s[2])) continue;
      group.x.push(p[a] + s[0], p[b] + s[0], null);
      group.y.push(p[a + 1] + s[1], p[b + 1] + s[1], null);
      group.z.push(p[a + 2] + s[2], p[b + 2] + s[2], null);
    }
  }

  function grouped(keyOf, add) {
    const groups = new Map();
    for (const piece of scene.pieces) {
      if (!shown(piece)) continue;
      const key = keyOf(piece);
      if (!groups.has(key)) {
        groups.set(key, {piece: piece, x: [], y: [], z: [], i: [], j: [], k: [],
                         starts: [], ids: []});
      }
      add(groups.get(key), piece);
    }
    return Array.from(groups.values());
  }

  // ROOT lights the scene from the camera: the light stands behind the eye, wherever it is.
  function headlight(camera) {
    const e = (camera && camera.eye) || {x: -1, y: 0, z: 0};
    const n = Math.hypot(e.x, e.y, e.z) || 1;
    return {x: 100000 * e.x / n, y: 100000 * e.y / n, z: 100000 * e.z / n};
  }

  // A piece picked is drawn solid, and everything else faded, so it shows from inside.
  const FADED = 0.25;

  function opacityOf(group) {
    if (state.picked < 0) return Math.min(1, group.piece.opacity * state.opacity);
    return group.picked ? 1 : group.piece.opacity * state.opacity * FADED;
  }

  function surfaceTrace(group) {
    return {
      type: "mesh3d", x: group.x, y: group.y, z: group.z, i: group.i, j: group.j, k: group.k,
      color: group.piece.colour, opacity: opacityOf(group),
      flatshading: true, hoverinfo: "none", showscale: false, showlegend: false,
      lighting: {ambient: 0.8, diffuse: 0.4, specular: 0.05, roughness: 0.9, fresnel: 0},
      lightposition: headlight(pending || currentCamera()),
    };
  }

  function lineTrace(group, colour, width) {
    return {type: "scatter3d", mode: "lines", x: group.x, y: group.y, z: group.z,
            line: {color: colour, width: width}, hoverinfo: "none", showlegend: false};
  }

  function outlineColour() {
    return dark() ? "#d0d0d0" : "#202020";
  }

  function dark() {
    const c = state.background.replace("#", "");
    const r = parseInt(c.slice(0, 2), 16), g = parseInt(c.slice(2, 4), 16);
    return 0.3 * r + 0.59 * g + 0.11 * parseInt(c.slice(4, 6), 16) < 128;
  }

  // A group whose every triangle or edge is clipped away is no trace at all.
  function surfaces() {
    const key = p => (p.id === state.picked ? "picked" : p.colour + "|" + p.opacity);
    meshes = state.style === 2 ? [] : grouped(key, addSurface).filter(group => group.i.length);
    for (const group of meshes) group.picked = group.ids.indexOf(state.picked) >= 0;
    return meshes.map(surfaceTrace);
  }

  function outlines() {
    if (state.style === 0) return [];
    const wire = state.style === 2;
    const groups = grouped(p => (wire ? p.colour : "outline"), addEdges).filter(g => g.x.length);
    return groups.map(g => lineTrace(g, wire ? g.piece.colour : outlineColour(), wire ? 2 : 1));
  }

  function highlight() {
    const piece = scene.pieces[state.picked];
    if (!piece || !shown(piece)) return [];
    const group = {x: [], y: [], z: []};
    addEdges(group, piece);
    return [lineTrace(group, "#ffb000", 5)];
  }

  function half(a) {
    return (scene.hi[a] - scene.lo[a]) / 2 * (1 + state.explode) * 1.02 || 1;
  }

  function guides() {
    const made = [];
    if (state.axes === 2) {
      const colours = ["#e03030", "#30b030", "#3060e0"];
      for (let a = 0; a < 3; a++) {
        const end = [0, 0, 0];
        end[a] = scene.centre[a] + half(a);
        made.push(lineTrace({x: [0, end[0]], y: [0, end[1]], z: [0, end[2]]}, colours[a], 4));
      }
    }
    if (state.reference) {
      const r = state.reference;
      made.push({type: "scatter3d", mode: "markers", x: [r[0]], y: [r[1]], z: [r[2]],
                 marker: {size: 6, color: "#ff3030"}, hoverinfo: "none", showlegend: false});
    }
    return made;
  }

  function axis(a) {
    const c = scene.centre[a], h = half(a);
    return {visible: state.axes === 1, range: [c - h, c + h], autorange: false,
            showbackground: false, color: state.foreground, title: {text: "xyz"[a]},
            gridcolor: dark() ? "#444444" : "#dddddd", zeroline: false, showspikes: false};
  }

  function currentCamera() {
    const kept = plot && plot.layout && plot.layout.scene && plot.layout.scene.camera;
    return kept ? JSON.parse(JSON.stringify(kept)) : null;
  }

  function layout() {
    const sizes = [0, 1, 2].map(half), most = Math.max.apply(null, sizes);
    const camera = pending || currentCamera();
    pending = null;
    const made = {
      paper_bgcolor: state.background, margin: {l: 0, r: 0, t: 0, b: 0}, showlegend: false,
      uirevision: "kept",
      scene: {bgcolor: state.background, aspectmode: "manual", dragmode: "orbit",
              aspectratio: {x: sizes[0] / most, y: sizes[1] / most, z: sizes[2] / most},
              xaxis: axis(0), yaxis: axis(1), zaxis: axis(2)},
    };
    if (camera) made.scene.camera = camera;
    return made;
  }

  function draw() {
    const traces = surfaces().concat(outlines(), highlight(), guides());
    document.body.style.background = state.background;
    const config = {displayModeBar: false, responsive: true, scrollZoom: true};
    xrd.drawn += 1;
    return Plotly.react(plot, traces, layout(), config).then(() => {
      narrowed();
      xrd.ready = true;
      post("drawn", {count: xrd.drawn});
    });
  }

  // ROOT's camera sees 30 degrees across, plotly's 45: its scene is told ROOT's, which it
  // reads each time it draws, so near and far look as they do in ROOT.
  const FIELD = Math.PI / 6;

  function narrowed() {
    const scene = plot._fullLayout && plot._fullLayout.scene && plot._fullLayout.scene._scene;
    const drawing = scene && scene.glplot;
    if (drawing && drawing.fovy !== FIELD) {
      drawing.fovy = FIELD;
      drawing.redraw();
    }
  }

  function pieceAt(point) {
    const group = meshes[point.curveNumber];
    if (!group || state.style === 2) return -1;
    const starts = group.starts;
    let low = 0, high = starts.length - 1;
    while (low < high) {
      const middle = (low + high + 1) >> 1;
      if (starts[middle] <= point.pointNumber) low = middle; else high = middle - 1;
    }
    return group.ids[low];
  }

  function status(text) {
    const box = document.getElementById("status");
    box.textContent = text;
    box.style.display = text ? "block" : "none";
  }

  function described(piece) {
    const d = piece.details, said = Object.keys(d).map(k => k + " " + d[k]);
    return [piece.path].concat(said).join("  \\u00b7  ");
  }

  function listen() {
    plot.on("plotly_click", event => {
      const id = event.points && event.points.length ? pieceAt(event.points[0]) : -1;
      xrd.pick(id, true);
    });
    plot.on("plotly_hover", event => {
      const id = event.points && event.points.length ? pieceAt(event.points[0]) : -1;
      status(id >= 0 ? described(scene.pieces[id]) : "");
    });
    plot.on("plotly_unhover", () => {
      status(state.picked >= 0 ? described(scene.pieces[state.picked]) : "");
    });
    plot.addEventListener("keydown", keyed);
    plot.on("plotly_relayout", changed => {
      const turned = Object.keys(changed).some(k => k.indexOf("scene.camera") === 0);
      const surfaces = (plot.data || []).map((t, n) => (t.type === "mesh3d" ? n : -1))
        .filter(n => n >= 0);
      if (turned && surfaces.length) {
        Plotly.restyle(plot, {lightposition: [headlight(currentCamera())]}, surfaces);
      }
    });
  }

  //: ROOT's keys (TGLEventHandler::HandleKey): the style, the colours, the camera.
  const KEYS = {
    r: () => xrd.set({style: 0}, true), t: () => xrd.set({style: 1}, true),
    w: () => xrd.set({style: 2}, true), e: () => xrd.switchColours(true),
    Home: () => post("reset"),
    "+": () => xrd.dolly(0.9), j: () => xrd.dolly(0.9),
    "-": () => xrd.dolly(1.1), k: () => xrd.dolly(1.1),
    ArrowUp: () => xrd.truck(0, 0.05), ArrowDown: () => xrd.truck(0, -0.05),
    ArrowLeft: () => xrd.truck(-0.05, 0), ArrowRight: () => xrd.truck(0.05, 0),
  };

  function keyed(event) {
    const act = KEYS[event.key] || KEYS[event.key.toLowerCase()];
    if (act) { act(); event.preventDefault(); }
  }

  xrd.load = function (data, reset) {
    for (const piece of data.pieces) {
      piece.points = decode(piece.p, Float32Array);
      piece.tris = decode(piece.t, Int32Array);
      piece.lines = decode(piece.e, Int32Array);
    }
    data.centre = [0, 1, 2].map(a => (data.lo[a] + data.hi[a]) / 2);
    const paths = new Map(data.pieces.map(p => [p.path, p.id]));
    const hidden = Array.from(state.hidden).map(id => scene.pieces[id] && scene.pieces[id].path);
    const picked = scene.pieces[state.picked] && scene.pieces[state.picked].path;
    scene = data;
    state.hidden = new Set(reset ? [] : hidden.filter(p => paths.has(p)).map(p => paths.get(p)));
    state.picked = !reset && paths.has(picked) ? paths.get(picked) : -1;
    if (!plot) {
      plot = document.getElementById("plot");
      return Plotly.newPlot(plot, [], layout(), {displayModeBar: false}).then(() => {
        listen();
        return draw();
      });
    }
    return draw();
  };

  // A scene file sets xrd.loading to its load's promise; this resolves once it is drawn.
  xrd.include = function (source) {
    return new Promise((resolve, reject) => {
      const tag = document.createElement("script");
      tag.src = source;
      tag.onload = () => resolve(xrd.loading);
      tag.onerror = reject;
      document.body.appendChild(tag);
    });
  };

  // Python's calls each carry a ticket, answered once what the call started has finished -
  // or failed, or thrown before it began - so Python never waits on one for ever. Each call
  // starts when the one before has finished: a pick waits for the scene loading before it.
  let chain = Promise.resolve();
  xrd.ticket = function (number, start) {
    const answer = () => post("done", {ticket: number});
    const run = () => {
      try {
        return start();
      } catch (failure) {
        console.error(failure);
        return null;
      }
    };
    chain = chain.then(run).then(answer, answer);
    return chain;
  };

  xrd.set = function (changes, fromPage) {
    Object.assign(state, changes);
    if (fromPage) post("settings", {style: state.style, background: state.background});
    return draw();
  };

  xrd.setCamera = function (camera) {
    pending = camera;
    return draw();
  };

  xrd.switchColours = function (fromPage) {
    const now = dark();
    return xrd.set({background: now ? "#ffffff" : "#000000",
                    foreground: now ? "#000000" : "#ffffff"}, fromPage);
  };

  xrd.pick = function (id, fromPage) {
    state.picked = scene.pieces[id] ? id : -1;
    const piece = scene.pieces[state.picked];
    status(piece ? described(piece) : "");
    if (fromPage) post("picked", {id: state.picked, path: piece ? piece.path : ""});
    return draw();
  };

  xrd.pickPath = function (path) {
    const piece = scene.pieces.find(p => p.path === path);
    return xrd.pick(piece ? piece.id : -1, false);
  };

  xrd.hide = function (id) {
    if (scene.pieces[id]) state.hidden.add(id);
    post("hidden", {count: state.hidden.size});
    return draw();
  };

  xrd.isolate = function (id) {
    state.hidden = new Set(scene.pieces.filter(p => p.id !== id).map(p => p.id));
    post("hidden", {count: state.hidden.size});
    return draw();
  };

  xrd.hidePicked = () => (state.picked >= 0 ? xrd.hide(state.picked) : draw());
  xrd.isolatePicked = () => (state.picked >= 0 ? xrd.isolate(state.picked) : draw());

  xrd.showAll = function () {
    state.hidden = new Set();
    post("hidden", {count: 0});
    return draw();
  };

  function turned(vector, axis, angle) {
    const c = Math.cos(angle), s = Math.sin(angle);
    const dot = vector.x * axis.x + vector.y * axis.y + vector.z * axis.z;
    const cross = {x: axis.y * vector.z - axis.z * vector.y,
                   y: axis.z * vector.x - axis.x * vector.z,
                   z: axis.x * vector.y - axis.y * vector.x};
    const out = {};
    for (const k of ["x", "y", "z"]) {
      out[k] = vector[k] * c + cross[k] * s + axis[k] * dot * (1 - c);
    }
    return out;
  }

  function unit(v) {
    const n = Math.hypot(v.x, v.y, v.z) || 1;
    return {x: v.x / n, y: v.y / n, z: v.z / n};
  }

  // TGLCamera::RotateRad: about the up direction by hRotate, then across it by vRotate.
  xrd.turn = function (horizontal, vertical) {
    const camera = currentCamera();
    if (!camera) return null;
    const up = unit(camera.up), eye = camera.eye;
    let moved = turned(eye, up, horizontal);
    const side = unit({x: up.y * moved.z - up.z * moved.y, y: up.z * moved.x - up.x * moved.z,
                       z: up.x * moved.y - up.y * moved.x});
    moved = turned(moved, side, vertical || 0);
    return Plotly.relayout(plot, {"scene.camera.eye": moved});
  };

  xrd.dolly = function (factor) {
    const camera = currentCamera();
    if (!camera) return null;
    const e = camera.eye;
    const eye = {x: e.x * factor, y: e.y * factor, z: e.z * factor};
    return Plotly.relayout(plot, {"scene.camera.eye": eye});
  };

  xrd.truck = function (across, upwards) {
    const camera = currentCamera();
    if (!camera) return null;
    const up = unit(camera.up), eye = unit(camera.eye), c = camera.center || {x: 0, y: 0, z: 0};
    const side = unit({x: up.y * eye.z - up.z * eye.y, y: up.z * eye.x - up.x * eye.z,
                       z: up.x * eye.y - up.y * eye.x});
    const moved = {};
    for (const k of ["x", "y", "z"]) moved[k] = c[k] + side[k] * across + up[k] * upwards;
    const e = camera.eye, eyeMoved = {};
    for (const k of ["x", "y", "z"]) eyeMoved[k] = e[k] + moved[k] - c[k];
    return Plotly.relayout(plot, {"scene.camera.center": moved, "scene.camera.eye": eyeMoved});
  };

  // TGLAutoRotator: the camera turned about the up direction, a step each tick.
  xrd.rotate = function (on, step) {
    if (spinner) clearInterval(spinner);
    spinner = null;
    state.rotating = !!on;
    if (step) state.spin = step;
    if (on) spinner = setInterval(() => xrd.turn(state.spin, 0), 40);
  };

  // A plot whose picture never settles is a WebGL context that has gone quiet: the plot is
  // purged and a new one put in its place - its canvas and GL context with it - and the scene
  // it was showing drawn into that, so the picture asked for next is of a page that is not the
  // one that stopped answering. The camera is the one it had; resolved once the redraw is.
  xrd.reloadPlot = function () {
    const kept = currentCamera(), old = document.getElementById("plot");
    if (!old || typeof Plotly === "undefined") return null;
    const fresh = document.createElement("div");
    fresh.id = "plot";
    fresh.tabIndex = 0;
    old.replaceWith(fresh);
    Plotly.purge(old);
    plot = fresh;
    meshes = [];
    xrd.drawn = 0;
    xrd.ready = false;
    pending = kept;
    return Plotly.newPlot(plot, [], layout(), {displayModeBar: false}).then(() => {
      listen();
      return draw();
    });
  };

  // A picture the page cannot make is a 'picture' event too, carrying why: a program waiting
  // for one hears of the failure at once instead of waiting out its own timeout, and asking
  // again is then its own decision. Nothing an image can fail with is left unhandled. Each
  // asking is ticketed, and keeps its picture under that ticket, so that an answer to an
  // earlier one - still in flight - cannot be mistaken for this one's.
  xrd.snapshot = function (width, height, format, ticket) {
    xrd.picture = null;
    xrd.pictures = {};
    const asked = {format: format || "png", width: width, height: height};
    const done = url => {
      if (!url) return failed("the page made no picture");
      xrd.picture = url;
      xrd.pictures[ticket] = url;
      post("picture", {ok: true, ticket: ticket, size: url.length});
      return url;
    };
    const failed = why => {
      const said = why && (why.message || why);
      post("picture", {ok: false, ticket: ticket, reason: String(said || "no reason given")});
      return null;
    };
    if (typeof Plotly === "undefined" || !Plotly.toImage) return failed("plotly.js is not loaded");
    if (!plot) return failed("the page has drawn nothing yet");
    let made;
    try {
      made = Plotly.toImage(plot, asked);
    } catch (err) {
      return failed(err);
    }
    return Promise.resolve(made).then(done, failed);
  };

  // What the page shows, for a program - and a test - to ask.
  xrd.summary = function () {
    const traces = (plot && plot.data) || [];
    return JSON.stringify({
      pieces: scene.pieces.length, shown: scene.pieces.filter(shown).length,
      traces: traces.length, meshes: traces.filter(t => t.type === "mesh3d").length,
      lines: traces.filter(t => t.type === "scatter3d").length,
      triangles: traces.reduce((n, t) => n + (t.i ? t.i.length : 0), 0),
      hidden: Array.from(state.hidden).sort((a, b) => a - b), picked: state.picked,
      style: state.style, background: state.background, rotating: state.rotating,
      axes: state.axes, explode: state.explode, opacity: state.opacity, depth: state.depth,
      clip: state.clip, camera: currentCamera(),
    });
  };
})();
"""
