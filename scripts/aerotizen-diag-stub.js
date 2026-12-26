(function () {
  var noop = function () {};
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
    mark: noop,
    done: noop,
    flush: noop,
    snapshot: function () { return { marks: [] }; }
  };
})();
