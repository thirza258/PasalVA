import test from "node:test";
import assert from "node:assert/strict";
import {
  PAGE_PATHS,
  normalizePath,
  pageFromPath,
  pathForPage,
} from "../components/layout/navigation.js";

test("every page has a unique path and round-trips", () => {
  const paths = Object.values(PAGE_PATHS);
  assert.equal(new Set(paths).size, paths.length);
  for (const [page, path] of Object.entries(PAGE_PATHS)) {
    assert.equal(pageFromPath(path), page);
    assert.equal(pathForPage(page), path);
  }
});

test("normalizes trailing slashes and strips query/hash", () => {
  assert.equal(normalizePath("/research/"), "/research");
  assert.equal(normalizePath("/research?query=x#answer"), "/research");
  assert.equal(normalizePath(""), "/");
  assert.equal(normalizePath("/"), "/");
});

test("landing is served at / and the workspace overview at /overview", () => {
  assert.equal(pageFromPath("/"), "landing");
  assert.equal(pageFromPath("/overview"), "overview");
  assert.equal(pathForPage("landing"), "/");
  assert.equal(pathForPage("overview"), "/overview");
});

test("unknown paths resolve to null so callers can fall back", () => {
  assert.equal(pageFromPath("/does-not-exist"), null);
  assert.equal(pageFromPath("/privacy.html"), null);
  assert.equal(pageFromPath("/research/extra"), null);
});