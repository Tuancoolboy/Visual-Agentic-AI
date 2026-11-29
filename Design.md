# DESIGN.md — Iridescent AI Assistant / Wallet Dashboard

> Implementation-ready design specification for an AI coding agent (Codex, Claude Code, Cursor, etc.).
> Reference: `image(20261129-090441).png` (2048 × 1536, 4:3). All measurements, colors, typefaces and motion values below are visual estimates or proposed implementation defaults, not extracted source design tokens. Use the reference image as the visual source of truth.

## 1. Product and visual direction

Build a premium, minimal, voice-first AI assistant landing screen with a conversational wallet interface. The visual hierarchy is: two-line headline → iridescent glass orb → suggested prompts → message composer. Secondary navigation stays on the left and wallet access stays at the top right.

- Mood: airy, futuristic, calm, premium, editorial and playful without looking like a game.
- Style: soft glassmorphism, pastel gradients, subtle refraction, translucent surfaces, generous whitespace, pill controls and near-black typography.
- Avoid: generic SaaS dashboard cards, dark mode, heavy borders, saturated full-page gradients, excessive blur, large sidebars, neon cyberpunk, dense data tables, or additional visible content not present in the reference.
- The orb is the only visually dominant colorful object. Keep other UI understated.
- Default to the exact English UI copy in section 6. Keep copy configurable for another product domain.

## 2. Implementation contract

Recommended stack (change only if the existing repository requires it):

- React + TypeScript + Vite
- CSS variables and standard CSS (or Tailwind using equivalent tokens)
- Lucide React for line icons
- CSS transitions / keyframes; no animation dependency is required
- Optional Three.js / React Three Fiber only if the project explicitly needs a live 3D orb. Prefer a dedicated transparent orb asset for close visual fidelity and low rendering cost.

Inspect the repository before changing code. Reuse its tooling, routing, API clients and component conventions. Do not rewrite existing backend logic or introduce unnecessary dependencies. If starting from scratch, implement a responsive single-page interface. No real wallet, transactions, voice backend, or model API should be fabricated; wire real integrations only when supplied. UI-only mock states must be clearly identifiable as such when activated.

## 3. Design tokens

### 3.1 Color palette

| Token | Suggested value | Usage |
| --- | --- | --- |
| `--text-primary` | `#29282B` | Headline, primary copy |
| `--text-secondary` | `#59565B` | Secondary labels |
| `--text-muted` | `#767276` | Placeholder, muted states |
| `--surface` | `#FFFFFF` | Composer interior |
| `--surface-glass` | `rgba(255,255,255,.65)` | Sidebar, wallet button |
| `--border-soft` | `rgba(70,60,75,.15)` | Small outlined pills |
| `--border-glass` | `rgba(255,255,255,.85)` | Outer glass frame |
| `--pastel-peach` | `#FCE9E4` | Upper-left wash |
| `--pastel-pink` | `#F9E7EC` | Lower wash |
| `--pastel-blue` | `#E3EDF9` | Upper-right wash |
| `--pastel-yellow` | `#F4F0D9` | Lower-left / composer border |
| `--pastel-lavender` | `#E6DDEC` | Accent gradient |
| `--pastel-mint` | `#E6F2E8` | Soft lower-left haze |
| `--accent` | `#EA73C6` | Send button |
| `--accent-hover` | `#D85AB0` | Send hover |
| `--focus` | `#7557A5` | Keyboard focus |

Use a darker pink such as `#A42D79` for small white-text buttons if the reference pink fails contrast testing. The pale gradient headline words should also be darkened if necessary for readability. Keep visual fidelity and accessibility in balance; do not rely on pastel color alone to communicate meaning.

### 3.2 Typography

- Primary font: `Inter`, fallback `system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif`.
- The source font is unknown; Inter is a close implementation choice. Prefer the existing project font if it matches.
- Heading: 36–40 px at the reference desktop size; 700–750 weight; line-height 1.18; letter-spacing -0.035em; centered. Responsive `clamp(26px, 2.8vw, 40px)`.
- UI / wallet label: 14 px, weight 500, line-height 1.4.
- Suggested prompts: 13 px, weight 400–500.
- Composer input: 14 px; composer action labels: 12 px.
- No all-caps labels or decorative display typefaces.

### 3.3 Geometry

| Token | Value |
| --- | --- |
| Spacing scale | 4, 8, 12, 16, 20, 24, 32, 40, 48, 64, 80 px |
| Outer frame radius | 20–24 px |
| Inner canvas radius | 16–18 px |
| Sidebar radius | 12 px |
| Composer outer radius | 24 px |
| Composer inner radius | 18–20 px |
| Buttons / chips | 999px |
| Sidebar width | 60–64 px |
| Sidebar icon size | 18–20 px |
| Active nav background | 46–48 px circle |
| Composer max width | 600 px at reference scale |
| Orb diameter | 280–300 px at reference scale |

### 3.4 Starter CSS variables

```css
:root {
  color-scheme: light;
  font-family: Inter, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
  --text-primary: #29282b;
  --text-secondary: #59565b;
  --text-muted: #767276;
  --surface: #fff;
  --surface-glass: rgba(255,255,255,.65);
  --border-soft: rgba(70,60,75,.15);
  --border-glass: rgba(255,255,255,.85);
  --pastel-peach: #fce9e4;
  --pastel-pink: #f9e7ec;
  --pastel-blue: #e3edf9;
  --pastel-yellow: #f4f0d9;
  --pastel-lavender: #e6ddec;
  --pastel-mint: #e6f2e8;
  --accent: #ea73c6;
  --accent-hover: #d85ab0;
  --focus: #7557a5;
  --radius-frame: 22px;
  --radius-composer: 24px;
  --shadow-frame: 0 24px 65px rgba(45,50,65,.15);
  --shadow-composer: 0 12px 24px rgba(135,90,120,.13);
  --gradient-canvas:
    radial-gradient(ellipse at 18% 5%, #fce9e4 0%, transparent 49%),
    radial-gradient(ellipse at 88% 20%, #e3edf9 0%, transparent 60%),
    radial-gradient(ellipse at 12% 58%, #f4f0d9 0%, transparent 52%),
    radial-gradient(ellipse at 45% 100%, #f9e7ec 0%, transparent 52%),
    #f9fafb;
  --gradient-rim: linear-gradient(105deg, #f4efd0, #f4dfe4 52%, #dce7fa);
  --gradient-nav: linear-gradient(135deg, #f2d4c9, #e8edcf 60%, #d8e7f2);
}
```

## 4. Layout and composition

The reference uses a 4:3 composition, scaled here to a 1408 × 1056 CSS-pixel reference viewport for easier implementation. Measurements are approximate. The hero and composer align to the **viewport center**, not to the center of the remaining space after subtracting the sidebar. The layout must adapt to other desktop aspect ratios.

| Element | Approximate reference bounds (x, y, width, height) | Positioning intent |
| --- | --- | --- |
| Outer glass frame | 44, 54, 1320, 948 | Inset ~3% horizontally, ~5% vertically |
| Inner canvas | 57, 67, 1294, 922 | 12–14 px inside frame |
| Sidebar | 69, 79, 61, 898 | Fixed inside left edge of canvas |
| Wallet button | 1167, 90, 161, 51 | Top-right, ~22 px from inner canvas edge |
| Headline | center x 704, top 199, ~460 × 75 | Upper center, two lines |
| Orb | 562, 354, 285, 285 | Centered, large gap under heading |
| Orb reflection | 570, 644, 270, 124 | Fades before prompt row |
| Prompt strip | 415, 769, 579, 32 | Centered, just above composer |
| Composer shell | 411, 813, 587, 117 | Centered, near bottom |

Desktop structure:

```text
Viewport (soft pastel atmosphere)
└── AppFrame (translucent outer border)
    └── AppCanvas (pastel glass panel)
        ├── Sidebar
        │   ├── Brand mark
        │   ├── Centered icon navigation
        │   └── Exit icon
        ├── HeaderActions (top right)
        │   └── Connect Wallet
        └── AssistantLanding (centered across canvas)
            ├── HeroHeading
            ├── OrbStage
            │   ├── Faint diagonal grid
            │   ├── GlassOrb + microphone icon
            │   └── Faded reflection
            └── AssistantControls
                ├── SuggestedPrompts
                └── MessageComposer
                    ├── Textarea
                    └── ComposerToolbar
```

Implementation strategy:

- Use a `min-height: 100dvh` viewport wrapper with responsive inset padding. Desktop frame: approximately `width: 94%;` and `min-height: 90dvh;` (avoid hard 4:3 sizing on widescreen). Keep page scrollable when the content does not fit.
- Use `position: relative` on the canvas. Place sidebar and header actions inside it; maintain z-index and clearance for the hero.
- Center the main column with grid/flexbox, reserving equal horizontal safety gutters on both sides. Suggested main column width: `min(100%, 720px)`.
- At tall desktop sizes, keep title around the upper 15–20% of the canvas and composer near its lower 6–7%. Allow the space around the orb to stretch.
- At shorter viewport heights, reduce vertical gaps and orb diameter before enabling normal page scrolling. Never hide the input behind the viewport.
- Layer order: background → grid → orb reflection → orb → content / nav → menus and dialogs.

## 5. Background, materials and imagery

### 5.1 App frame

- Outside the app: soft grey-peach haze at left, icy blue at right, light neutral near the bottom; a broad diffuse shadow under the glass frame.
- Outer frame: 1 px translucent white border, low-opacity glass fill, subtle blur (`backdrop-filter: blur(18px)`), 12–14 px padding. Add a solid/translucent fallback when blur is unsupported.
- Inner canvas: use `--gradient-canvas`; keep the color patches broad and low contrast. Do not use a sharply divided linear rainbow.
- Add a very subtle diagonal diamond lattice only behind the orb. A pair of `repeating-linear-gradient(45deg, ...)` and `repeating-linear-gradient(-45deg, ...)`, with a radial mask, is sufficient. Suggested line alpha .05–.08, spacing 14–18 px. Fade smoothly at edges. The grid is decorative and non-interactive.

### 5.2 Hero orb — signature asset

The reference has a polished, transparent, nearly spherical glass object. Its upper half is luminous magenta/pink, the center is translucent pink and pale lavender, and the bottom has cyan/teal refraction. There are dark wine-purple rim details, a thin multicolor refracted edge, curved glossy white specular highlights (particularly upper left and lower right), and a small centered white microphone glyph. A vertically mirrored reflection sits just below the orb and fades into the background.

Preferred implementation:

1. Use a custom or properly licensed transparent PNG/WebP orb asset, cropped tightly to the sphere, at 2x or greater resolution. Suggested path: `public/assets/iridescent-orb.webp`.
2. Render with `object-fit: contain`, size `clamp(180px, 21vw, 300px)` on desktop (responsive overrides below).
3. Duplicate the image for the reflection: `transform: scaleY(-1)`; use a vertical `mask-image: linear-gradient(to bottom, #000 0%, transparent 85%)` on a wrapper and set opacity to roughly .25–.40. Keep the reflection decorative and noninteractive.
4. Overlay a tiny white mic icon (16–20 px) at the center, with sufficient visibility and an accessible voice control if clickable.
5. If no dedicated orb asset exists, implement a CSS/SVG fallback with nested radial gradients, asymmetric highlights, rim shading and a cyan lower glow. A plain pink gradient circle is not adequate. Do not claim that the fallback reproduces physical refraction exactly.

Optional 3D path: a sphere with a physical/transmission material, environment lighting, iridescence and soft highlights. Use a static fallback for weak devices, reduced motion or WebGL failure. Do not create a heavyweight 3D runtime just for a static screenshot match.

**Asset generation brief (if needed):** isolated perfectly round transparent iridescent glass sphere, centered frontal view, vivid pink/magenta interior with cyan turquoise base, rich dark purple refracted rim, thin rainbow glass edge, glossy curved white reflections, premium product-render lighting, transparent background, no text, no icons, no floor reflection. Generate the reflection and mic overlay in the UI, not in the asset.

The uploaded screenshot is a reference, not a full-screen background image or a bundled production asset. Do not render the entire screenshot as the interface.

## 6. Components and exact landing copy

### 6.1 Sidebar

- Narrow vertical translucent white rail, rounded corners, full inner canvas height with ~12 px top/bottom margin.
- Top: a metallic, softly reflective C-shaped brand mark (approximately 30 px). Use existing logo or a simple original SVG placeholder if no logo is provided.
- Center cluster: Sparkles (assistant / active), MessagesSquare or similar (history), Settings. Icons in near-black, 18–20 px, approximately 48–50 px center-to-center spacing.
- Active icon: pastel gradient circular background. Others are transparent until hover/focus.
- Bottom: LogOut icon. Provide accessible names and tooltips; logout should require a real session or display a clear unavailable state.

### 6.2 Wallet connection

- Copy: `Connect Wallet`.
- Rounded translucent white pill, 160 × 50 px approximate. Horizontal padding 14–16 px.
- Circular pastel icon background, 28 px, with Plus icon; 8 px gap to label.
- UI states: disconnected, connecting, connected, failure. Connected state may display a shortened address when real wallet data exists. Never fake a connected account.
- If a real integration is unavailable, open an explicitly labeled demo/unavailable dialog. Never ask for a private key or seed phrase. Do not enable real financial actions in a visual prototype.

### 6.3 Hero heading

Exact line breaks on desktop:

```text
AI Powers Easy Wallet And
Voice Access
```

- `AI Powers` and `And` are soft muted pink/lavender gradient accents in the reference. `Easy Wallet` and `Voice Access` are near-black and bold.
- Use real HTML text, not text baked into an image. Keep the accent text readable. On narrow screens, allow natural wrapping.

### 6.4 Suggested prompts

Use a single horizontal row above the composer. Order and visible labels:

| Icon suggestion (Lucide) | Label | Behavior |
| --- | --- | --- |
| Feather | Market Update | Prefill a market summary prompt |
| TrendingUp | Top Gainers | Prefill a top gainers prompt |
| WalletCards | My Portfolio | Prefill portfolio question |
| Search / ChartNoAxesCombined | Trending Tokens | Prefill trending tokens question |
| Ellipsis | (icon only) | Reveal more suggestions in a menu |

- 32–34 px height, border `--border-soft`, lightly translucent white, no strong shadow, radius 999px.
- Icon 14 px; gap 6 px; horizontal padding 12–14 px; row gap 8 px.
- Keep on one line at reference width; wrap or allow a visible horizontal scrolling affordance on mobile.
- Suggested behavior is an implementation default; the screenshot does not define interactions. Prefill rather than automatically submit to keep user control.

### 6.5 Message composer

- Width ~586 px on reference screen, max-width 600 px; height ~116 px before expansion.
- Outer shell: 7–8 px pastel yellow → pink → blue gradient rim, 24 px radius, broad soft pink-grey shadow.
- Inner: white surface, 18–20 px radius, 11–12 px padding.
- Textarea placeholder: `Ask me anything...`.
- Textarea is transparent, borderless, with no browser default resize handle; supports multiline and grows to max ~160 px before scrolling.
- Bottom toolbar uses flexbox: `Attach` + `Deep Think` on left, `Voice` + `Send` on right.
- Attach: Paperclip icon and label; slim white outline pill.
- Deep Think: Lightbulb icon and label; subtle tinted pill; toggles a boolean and reflects state with `aria-pressed`.
- Voice: AudioLines or Mic icon and label; outline pill.
- Send: Send icon and label; pink filled pill, white foreground if it passes contrast testing, otherwise deepen the fill. Ensure disabled state is distinguishable.
- Toolbar controls around 28–30 px tall visually; enlarge actual touch targets on mobile. Composer is the primary interaction surface.

## 7. Interaction, motion and UI states

The source image is static. The behaviors below are proposed, not evidence of existing product logic.

| Interaction | Implementation |
| --- | --- |
| Hover | Subtle surface tint, no exaggerated scaling |
| Press | Optional scale(.98), 120–160 ms |
| Focus | Visible 2 px focus ring, 2 px offset |
| Orb idle | Optional slow ~6 s breathing glow, minimal scale change (1 → 1.015) |
| Voice listening | Gentle ring pulse, explicit listening status, stop action |
| Voice processing | Slow progress indication, no fake transcript |
| Suggestion click | Fill input and focus textarea |
| Enter | Send non-empty text (except during IME composition) |
| Shift+Enter | Newline |
| Attach | Open native file picker; show selected file chips and remove action |
| Deep Think | Toggle optional mode; pass only if supported by backend |
| Send | Submit through existing API or show explicitly labeled mock interaction |
| Loading / error | Show an accessible status, avoid duplicate sends, offer retry when appropriate |

- Normal transitions: 160–220 ms, `cubic-bezier(.2,.8,.2,1)`.
- Respect `prefers-reduced-motion`; disable decorative animation in that mode.
- Request microphone permission only after explicit user action. Clearly show active recording and support stopping. If no recording integration exists, do not simulate real listening.
- Keep the initial screenshot state free of extra chat bubbles, overlays, and notifications. An actual conversation view is outside the visual reference and can be implemented later if requested.

## 8. Responsive behavior

| Width | Layout |
| --- | --- |
| ≥ 1200 px | Full frame and side rail; centered headline/orb/composer, horizontal prompt row |
| 768–1199 px | Slightly smaller frame insets, 52–60 px rail, reduced hero gaps, orb ~220–265 px |
| < 768 px | Outer inset 8–12 px; compact header; replace rail with accessible compact navigation or drawer; orb ~170–220 px; suggestions wrap/scroll; composer fills available width |
| < 380 px | Toolbar may wrap; retain attachment, voice and submit access; never clip input |

At low heights (e.g. landscape phones or short laptop windows), use natural document scrolling rather than fixed vertical positions. Avoid overlaps between orb reflection and controls. On mobile, account for safe-area insets and virtual keyboard using `dvh` and normal flow. Target touch hit areas of at least 44 × 44 px where practical. The mobile composition is an adaptation, not present in the uploaded reference.

## 9. Accessibility and quality

- Semantic `main`, `nav`, buttons, and form; one `h1`.
- Provide accessible names for icon-only controls; decorative grid, orb reflections and noninteractive art must be hidden from assistive technology.
- Label textarea independently of its placeholder. Announce message/recording status with appropriate live regions.
- Support keyboard tab order, Escape to dismiss menus/dialogs, and proper focus restoration.
- Target WCAG AA contrast (4.5:1 normal text, 3:1 large text and relevant UI components). Pastel decorations should not encode meaning alone.
- Use no horizontal page overflow at 320 px. Verify keyboard access and reduced-motion behavior.
- Avoid layout shifts: reserve space for hero assets and use local or system fallback fonts.
- Optimize images; do not animate expensive full-page filters or add unnecessary rendering loops.

## 10. Suggested file structure

Adapt to repository conventions; this is not a requirement to reorganize existing code.

```text
src/
├── App.tsx
├── components/
│   ├── AppShell.tsx
│   ├── Sidebar.tsx
│   ├── WalletButton.tsx
│   ├── HeroHeading.tsx
│   ├── GlassOrb.tsx
│   ├── SuggestedPrompts.tsx
│   └── MessageComposer.tsx
├── hooks/
│   └── useAssistant.ts
├── styles/
│   ├── tokens.css
│   ├── global.css
│   └── assistant.css
└── types/
    └── assistant.ts
public/
└── assets/
    └── iridescent-orb.webp  # optional asset, not supplied with this spec
```

Suggested component state: `message`, `attachments`, `deepThink`, `voiceStatus`, `walletStatus`, `isSending`, `error`, `activeNav`. Keep UI state local unless already shared by app architecture. Use existing API adapters; never embed credentials in frontend code.

## 11. Build order for the coding agent

1. Inspect project files and identify stack and existing components. Do not change unrelated files.
2. Define reusable design tokens and the background/glass frame.
3. Implement shell, navigation and top-right action.
4. Build headline, orb stage, reflection, prompt strip and composer.
5. Implement available interactions, focus states and responsive behavior. Explicitly identify UI-only features.
6. Run build, typecheck and lint if available. Inspect screenshots at 1408×1056, 1440×900, 1280×720, 768×1024, and 390×844 CSS pixels when the environment supports rendering.
7. Compare with the reference and refine layout, whitespace, pastel balance, orb detail, and typography. Prioritize geometry and asset fidelity over extra features.
8. Report changed files, validation results, missing assets, mock integrations and any intentional deviations.

## 12. Acceptance checklist

- [ ] Screen matches the reference's visual hierarchy and alignment at the 4:3 reference viewport.
- [ ] Outer inset glass frame, narrow sidebar and top-right wallet pill are present.
- [ ] Heading uses the exact two-line copy and soft accent treatment on desktop.
- [ ] Orb has rich pink/cyan glass appearance, highlights, microphone overlay and fading reflection; no flat substitute without disclosure.
- [ ] Prompt pills appear in the specified order, directly above the rounded pastel-rim composer.
- [ ] Composer actions match the reference; all visible controls work or clearly communicate unavailable integrations.
- [ ] Main content remains centered and usable at desktop, tablet and mobile widths/heights.
- [ ] Contrast, keyboard navigation, accessible labels, and reduced motion are verified.
- [ ] No full-screen screenshot background, invented backend, exposed secrets, or unrelated UI additions.
- [ ] Build checks pass where supported; unverified items and asset limitations are reported.

## 13. Copy-paste implementation prompt

```text
Read Design.md completely and inspect the existing repository. Build the UI using the attached reference screenshot as the visual source of truth. Follow the component hierarchy, tokens, responsive rules and acceptance checklist. Preserve existing application behavior and use its current stack; if this is a fresh project, use React + TypeScript + Vite and CSS with Lucide icons.

Match the reference's soft pastel glass frame, narrow sidebar, centered headline, iridescent pink/cyan glass orb with reflection, suggestion chips and gradient-rim message composer. Do not use the screenshot itself as the rendered UI. Use a suitable dedicated orb asset if available; otherwise implement a carefully layered CSS/SVG fallback and report the fidelity limitation. Keep real backend integrations separate from mock behavior.

Implement the UI, run available validation, and refine it against the reference at desktop and mobile sizes. At the end, summarize the changed files, validation results, unavailable integrations, and any deviations from Design.md. Do not add unrelated features or redesign the interface.
```
