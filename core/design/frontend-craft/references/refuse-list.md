# Refuse list: the generic interface

These are defaults that show nobody decided. A pinned brief can ask for any of them; reaching for one
when the brief is silent is the defect. The fix is to rewrite the element, not to soften it.

## Page structure

| Pattern | Why it fails | Instead |
|---|---|---|
| Grid of same-size cards (icon, title, two lines) as the page structure | reads as a template; hides hierarchy | one lead idea, then varied rhythm (split, list, table, media) |
| Card inside a card | double containers, double padding | one container, separation by space or a rule |
| Small uppercase label above every heading | noise; the heading should carry itself | delete it |
| Section numbers 01, 02, 03 | decoration unless order matters to the reader | remove, or use when the sequence is real |
| Hero with a giant metric and three small stats | the most copied dashboard look | show the number in context of the decision it supports |
| Modal for a task that needs no interruption | breaks flow and focus | inline panel or page |
| Three equal pricing towers | no recommendation | emphasize the recommended plan by content, not height |

## Surface

| Pattern | Instead |
|---|---|
| Gradient text for emphasis | weight or size |
| Purple-to-blue gradient as brand | neutral base plus one considered accent from the tokens |
| Glass and blur as decoration | a solid surface; blur only where it carries meaning (overlay on content) |
| Colored border-left or border-right thicker than 1 px on cards and alerts | icon plus tinted background, or a heading |
| Hard offset shadow (no blur) outside a brutalist world | the elevation tokens |
| Gray text on a colored surface | tint secondary text from the surface hue |
| Pure black background | the darkest neutral token |
| More than one accent color | one accent; status colors only for status |
| Monospace for "technical feel" | monospace only for code, data, measurements |
| Emoji or unicode symbols as icons | one icon library or authored SVG |
| Geometric mask pretending to cut out a photo subject | a real alpha matte, or no cutout |

## Motion

- The same fade-up on every section. Choose one authored moment.
- Animating width, height, top or left. Use transform and opacity.
- Infinite decorative loops near content the user reads.
- Removing all motion for reduced-motion users in a way that also removes state feedback.

## Content

- "John Doe", "Acme", placeholder Latin, round fake numbers (99.99%, 50%).
- Marketing clichés ("elevate", "seamless", "unleash", "next-gen", "game-changer").
- Exclamation marks in success messages; "Oops" in errors.
- Title Case On Every Heading when the product writes in sentence case.
- Real names of companies, clients or people in examples or placeholders.

## Theme

- Light or dark chosen by product category. Choose by the use scene: who, where, what light.
- A page that does not lock its theme and inherits the other one from the app shell.
- One section in the opposite theme inside an otherwise consistent page.
