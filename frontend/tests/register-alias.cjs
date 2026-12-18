const Module = require("node:module");
const path = require("node:path");

const origResolve = Module._resolveFilename;
const srcRoot = path.resolve(__dirname, "..", ".test-dist", "src");

Module._resolveFilename = function (request, parent, isMain, options) {
  if (request.startsWith("@/")) {
    const mapped = path.join(srcRoot, request.slice(2));
    return origResolve.call(this, mapped, parent, isMain, options);
  }
  return origResolve.call(this, request, parent, isMain, options);
};
