# Design system and source notes

The seven JPGs informed the horizon, editorial photography, restrained effects, metric hierarchy and compact operations views. The linked Figma file was reviewed in public view at board scale. It shows 17 dark and 17 light preliminary frames. No external file was edited. The three named handoff documents and seven images were in Downloads. No design-handoff folder or token JSON was found there or in the repository. Color values came from the brief and visual PDF.

## Foundations

The [shared palette](../../frontend/src/design-tokens.json) contains the 16 matching semantic colors from the PDF and brief. The DaisyUI configuration in frontend/tailwind.config.cjs imports it. Both generated theme objects matched their pre-extraction values. The dark theme is sandeshvani, the light theme is daylight. The root data-theme is restored before React starts. Storage denial leaves switching available for the current page. Semantic CSS aliases in src/index.css cover canvas, surface, muted copy, primary action, hover, active, focus, overlay and charts. The 248 px rail reduces to 72 px and wraps to horizontal navigation below desktop. The top bar has a 64 px minimum, separate from the simulation warning. System fonts and the existing Mukta package avoid external font requests.

## Components

- Brand and ThemeSwitch share the original voice mark and a labeled theme action. [Four mark options](marks.svg) show the provisional choice.
- Button keeps existing variants, pending state and native disabled behavior. FormField and Input retain existing validation and error handling.
- WorkspaceDialog uses the native modal focus boundary and restores focus on close. It blocks Escape while saving. ConfirmDialog remains the existing confirmation primitive.
- StatTile handles missing values with a dash. RunChart pairs each bar with a date, campaign and delivered/total counts from the latest eight comparisons. Only simulated records are shown. No estimated reach data is introduced.
- DataTable retains its loading, retry and empty states. The studio inspector presents draft length and validation warnings. Version creation, approval and delivery remain in their existing API clients.
- The community photograph is an original generated illustration of a fictional scene, exported as JPEG. The landing preview is from the redesigned Chromium workflow using synthetic data. Both are stored locally in frontend/public. The SVG mark and CSS horizon were drawn for this implementation. No reference logos or Figma assets were copied. No package changes.

[Contrast calculations](contrast.md) · [Side-by-side review](gallery.html) · [Coverage matrix](PARITY.md)
