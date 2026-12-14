import globals from "globals";

const correctness = {
  "no-constant-condition": "error",
  "no-cond-assign": "error",
  "no-dupe-keys": "error",
  "no-func-assign": "error",
  "no-self-assign": "error",
  "no-sparse-arrays": "error",
  "no-unreachable": "error",
  "no-unsafe-negation": "error",
  "no-async-promise-executor": "error",
  "valid-typeof": "error",
  "use-isnan": "error",
};

export default [
  {
    files: ["**/*.js", "**/*.mjs", "**/*.cjs"],
    languageOptions: {
      ecmaVersion: 2023,
      sourceType: "module",
      globals: { ...globals.browser, ...globals.node },
    },
    rules: correctness,
  },
  {
    ignores: ["**/node_modules/**", "**/dist/**", "**/build/**", "**/*.min.js", "**/vendor/**", "**/assets/**"],
  },
];
