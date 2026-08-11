import js from "@eslint/js";
import tseslint from "typescript-eslint";
import react from "eslint-plugin-react";
import reactHooks from "eslint-plugin-react-hooks";
import jsxA11y from "eslint-plugin-jsx-a11y";
import globals from "globals";

export default tseslint.config(
  {
    ignores: [
      "**/node_modules/**",
      "**/dist/**",
      "**/.venv/**",
      "**/.vite/**",
      // Next.js build output and its generated ambient types. Both are machine-written and
      // regenerated on every build, so linting them reports thousands of findings nobody can
      // action and drowns the ones in our own source.
      "**/.next/**",
      "**/next-env.d.ts",
    ],
  },
  js.configs.recommended,
  ...tseslint.configs.recommended,
  {
    files: ["**/*.{ts,tsx}"],
    rules: {
      "@typescript-eslint/no-unused-vars": [
        "error",
        { argsIgnorePattern: "^_", varsIgnorePattern: "^_", caughtErrorsIgnorePattern: "^_" },
      ],
    },
  },
  // The reader is React (ADR-025). tsx files get React + hooks + jsx-a11y linting so
  // accessibility regressions are caught statically alongside the axe runtime gate (G4).
  {
    files: ["**/*.tsx"],
    languageOptions: {
      globals: { ...globals.browser },
    },
    settings: { react: { version: "18" } },
    plugins: {
      react,
      "react-hooks": reactHooks,
      "jsx-a11y": jsxA11y,
    },
    rules: {
      ...react.configs.flat.recommended.rules,
      ...reactHooks.configs.recommended.rules,
      ...jsxA11y.flatConfigs.recommended.rules,
      // The react-jsx runtime (tsconfig jsx: "react-jsx") makes the React import implicit.
      "react/react-in-jsx-scope": "off",
      "react/jsx-uses-react": "off",
    },
  },
);
