// SPDX-License-Identifier: AGPL-3.0-or-later
import { FONT_OPTIONS, SYSTEM_FONT_NAME } from "@pyxie/api-client";
import { readFileSync } from "node:fs";
import path from "node:path";
import { expect, it } from "vitest";
import { dependencies } from "../../package.json";

const appRoot = path.resolve(import.meta.dirname, "../..");
const bundledFamilies = Object.keys(dependencies)
  .filter((name) => name.startsWith("@fontsource"))
  .map((name) => {
    const css = readFileSync(path.join(appRoot, "node_modules", name, "index.css"), "utf-8");
    return css.match(/font-family:\s*['"]([^'"]+)['"]/)?.[1];
  });

it.each(FONT_OPTIONS.filter(({ name }) => name !== SYSTEM_FONT_NAME))(
  "$name's stack starts with a bundled font family",
  ({ stack }) => {
    expect(bundledFamilies).toContain(stack.match(/^"([^"]+)"/)?.[1]);
  },
);
