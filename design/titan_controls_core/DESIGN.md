---
name: Titan Controls Core
colors:
  surface: '#f7f9fb'
  surface-dim: '#d8dadc'
  surface-bright: '#f7f9fb'
  surface-container-lowest: '#ffffff'
  surface-container-low: '#f2f4f6'
  surface-container: '#eceef0'
  surface-container-high: '#e6e8ea'
  surface-container-highest: '#e0e3e5'
  on-surface: '#191c1e'
  on-surface-variant: '#464555'
  inverse-surface: '#2d3133'
  inverse-on-surface: '#eff1f3'
  outline: '#777587'
  outline-variant: '#c7c4d8'
  surface-tint: '#4d44e3'
  primary: '#3525cd'
  on-primary: '#ffffff'
  primary-container: '#4f46e5'
  on-primary-container: '#dad7ff'
  inverse-primary: '#c3c0ff'
  secondary: '#505f76'
  on-secondary: '#ffffff'
  secondary-container: '#d0e1fb'
  on-secondary-container: '#54647a'
  tertiary: '#7e3000'
  on-tertiary: '#ffffff'
  tertiary-container: '#a44100'
  on-tertiary-container: '#ffd2be'
  error: '#ba1a1a'
  on-error: '#ffffff'
  error-container: '#ffdad6'
  on-error-container: '#93000a'
  primary-fixed: '#e2dfff'
  primary-fixed-dim: '#c3c0ff'
  on-primary-fixed: '#0f0069'
  on-primary-fixed-variant: '#3323cc'
  secondary-fixed: '#d3e4fe'
  secondary-fixed-dim: '#b7c8e1'
  on-secondary-fixed: '#0b1c30'
  on-secondary-fixed-variant: '#38485d'
  tertiary-fixed: '#ffdbcc'
  tertiary-fixed-dim: '#ffb695'
  on-tertiary-fixed: '#351000'
  on-tertiary-fixed-variant: '#7b2f00'
  background: '#f7f9fb'
  on-background: '#191c1e'
  surface-variant: '#e0e3e5'
typography:
  display-lg:
    fontFamily: Inter
    fontSize: 48px
    fontWeight: '600'
    lineHeight: 56px
    letterSpacing: -0.02em
  headline-lg:
    fontFamily: Inter
    fontSize: 32px
    fontWeight: '600'
    lineHeight: 40px
    letterSpacing: -0.01em
  headline-md:
    fontFamily: Inter
    fontSize: 24px
    fontWeight: '500'
    lineHeight: 32px
    letterSpacing: -0.01em
  body-lg:
    fontFamily: Inter
    fontSize: 18px
    fontWeight: '400'
    lineHeight: 28px
    letterSpacing: '0'
  body-md:
    fontFamily: Inter
    fontSize: 16px
    fontWeight: '400'
    lineHeight: 24px
    letterSpacing: '0'
  body-sm:
    fontFamily: Inter
    fontSize: 14px
    fontWeight: '400'
    lineHeight: 20px
    letterSpacing: '0'
  label-md:
    fontFamily: Inter
    fontSize: 12px
    fontWeight: '500'
    lineHeight: 16px
    letterSpacing: 0.02em
  headline-lg-mobile:
    fontFamily: Inter
    fontSize: 28px
    fontWeight: '600'
    lineHeight: 36px
rounded:
  sm: 0.25rem
  DEFAULT: 0.5rem
  md: 0.75rem
  lg: 1rem
  xl: 1.5rem
  full: 9999px
spacing:
  base: 8px
  xs: 4px
  sm: 8px
  md: 16px
  lg: 24px
  xl: 32px
  2xl: 48px
  3xl: 64px
---

## Brand & Style
The design system embodies a "White-first" philosophy, prioritizing clarity, precision, and a calm intellectual presence. It is a high-fidelity enterprise environment that draws inspiration from modern productivity tools like Linear and the refined aesthetics of Apple. 

The visual style is **Minimalist-Elegant**, characterized by:
- **Spatial Logic:** A sense of layered depth where the most critical information sits on the highest "physical" plane.
- **Subdued Precision:** A rejection of loud, saturated elements in favor of micro-adjustments in gray scales and soft shadows.
- **Confident Restraint:** Using white space as a functional tool to reduce cognitive load in complex data environments.
- **Professional Warmth:** Moving away from "clinical" cold blues toward warmer neutrals to ensure the interface feels approachable yet authoritative.

## Colors
The palette is built on a foundation of "Warm White" and "Soft Slate." 
- **Primary (Indigo):** A sophisticated deep indigo used sparingly for primary actions and active states. It should never overwhelm the layout.
- **Secondary (Slate):** Used for iconography and supporting text to maintain a soft contrast ratio.
- **Neutral (Ghost Gray):** A range of grays from `#F8FAFC` to `#E2E8F0` used for background layering and subtle borders.
- **Contrast:** Avoid `#000000` (Pure Black). Use `#0F172A` (Deep Navy/Slate) for primary text to keep the interface feeling premium and soft on the eyes.

## Typography
Inter is used across the entire system for its exceptional legibility and systematic feel.
- **Scale:** High contrast between Display and Body levels helps establish immediate hierarchy in data-heavy screens.
- **Weighting:** Use `Medium (500)` for interactive elements and `SemiBold (600)` for primary headlines. 
- **Tracking:** Apply a slight negative letter-spacing (-1% to -2%) for display sizes to give a tighter, more "designed" appearance.
- **Function:** Body-sm (14px) is the workhorse for enterprise grids and sidebars.

## Layout & Spacing
The layout follows a strict **8px linear grid system**. 
- **Fluidity:** Dashboards should be fluid but capped at a max-width of 1440px to maintain readability.
- **Generosity:** This design system leans toward larger-than-standard margins (32px to 48px on desktop) to evoke a premium feel.
- **The Sidebar:** A fixed 280px sidebar on the left, using a "surface-container" color (`#F8FAFC`) to separate navigation from the primary workspace.
- **Grid:** A 12-column system with 24px gutters is the standard for content organization within cards.

## Elevation & Depth
This design system uses **Ambient Shadows** and **Tonal Layering** to create a sense of object permanence.
- **Layer 0 (Background):** Pure White (`#FFFFFF`).
- **Layer 1 (Sub-navigation/Sidebar):** Ghost Gray (`#F8FAFC`) with no shadow.
- **Layer 2 (Cards/Panels):** Pure White with a "Product Shadow." Use a dual-shadow approach: 
    * *Shadow 1:* 0px 1px 2px rgba(0,0,0,0.05)
    * *Shadow 2:* 0px 4px 12px rgba(0,0,0,0.03)
- **Layer 3 (Modals/Popovers):** Deep Floating Shadow.
    * *Shadow:* 0px 20px 40px rgba(0,0,0,0.1)
- **Outlines:** Use a 1px border of `#F1F5F9` on cards even when shadows are present to define the edges in bright lighting.

## Shapes
A "Medium Rounded" aesthetic is applied to balance professionalism with modern warmth.
- **Standard Radius:** 8px (`0.5rem`) for cards, input fields, and buttons.
- **Container Radius:** 12px to 16px for large modal containers or dashboard sections.
- **Micro Radius:** 4px for small items like checkboxes and tags to maintain a "sharp" professional look.

## Components
- **Buttons:** 
    - *Primary:* Indigo background, white text. Subtle 1px inner light border for a tactile "pressed" look.
    - *Secondary:* White background, soft slate border (`#E2E8F0`), deep slate text.
- **Input Fields:** Minimum height of 40px. Use a subtle inner shadow (1px, inset) to create a "hollow" field effect, with a 2px Indigo border on focus.
- **Floating Panels:** Use for side-filters or secondary actions. These should have a Backdrop Blur (Blur: 12px) if positioned over content.
- **Chips/Status:** Use low-saturation backgrounds (e.g., Soft Green for "Active", Soft Amber for "Pending") with darker text of the same hue to keep them professional rather than alarming.
- **Data Tables:** Remove all vertical borders. Use 1px horizontal lines (`#F1F5F9`). Row hover states should use a subtle shift to `#F8FAFC`.
- **Micro-interactions:** All hover states should have a 150ms ease-in-out transition. Buttons should scale down slightly (0.98) on click to provide tactile feedback.