(function () {
  var noop = function () {};
  var loaded = typeof document !== 'undefined' && document.readyState === 'complete';
  var queue = [];
  if (!loaded && typeof window !== 'undefined' && window.addEventListener) {
    window.addEventListener('load', function () {
      loaded = true;
      var q = queue.splice(0);
      for (var i = 0; i < q.length; i++) window.setTimeout(q[i], 0);
    });
  }
  window.AeroDiagnostics = {
    record: function () { return null; },
    captureError: noop,
    flush: noop,
    flushStorage: noop,
    ingest: function () { return false; },
    attach: noop,
    health: function () { return {}; },
    snapshot: function () { return { schema_version: 1, health: {}, records: [] }; }
  };
  window.AeroStartup = {
    trace: { script_at: Date.now(), navigation_at: null, marks: [] },
    mark: noop,
    captureLaunch: noop,
    afterLoad: function (cb) {
      if (typeof cb !== 'function') return;
      if (loaded) window.setTimeout(cb, 0);
      else queue.push(cb);
    },
    done: noop,
    flush: noop,
    snapshot: function () { return { marks: [] }; }
  };
})();
