# Ingredient profile

What is in the recipe library's ingredient lines, every oddity found, and what happens to each.
Part A of the move to Supabase. Nothing in the app or the database uses this yet.

**Measured 2026-12-31 against the live database:** 4,327 lines in 334 recipes became 4,405
ingredient rows and 594 ingredients. 4,381 rows are settled, 24 carry a question, and one line
was a heading saved as an ingredient ("Optional:"). Counts move as recipes are added, so rerun
rather than quoting these.

## The oddities

Rows counted from the sorted result. A row can appear more than once.

| Oddity | Rows | What happens | Example |
|---|---:|---|---|
| No amount | 576 | Blank, never invented. Background weight marked "estimated" | "milk of choice" → milk, any kind |
| Vague amount | 204 | Kept as a unit | "Handful of spinach" → 1 handful spinach |
| Alternatives | 224 | First is the ingredient, the rest saved beside it | "miracle whip (120g) or mayo" → 120 g Miracle Whip (½ cup); or mayonnaise |
| Same thing named twice | - | Kept once | "scallions or green onions" → spring onions |
| Several ingredients in one line | 50 lines | One row each | "water + 1 tsp arrowroot" → two rows |
| "Each" | 3 lines | Full amount to every one | "1 tbsp each garlic and ginger" |
| One amount shared, no "each" | 7 lines | Split and marked as a question | "2 tbsp chopped pecans and pumpkin seeds" |
| Ranges | 98 | Midpoint, both ends kept | "2-3 cloves" → 2½ garlic cloves (2-3) |
| Range with no neat midpoint | 2 | The range itself is shown | "1/4-1/3 of an onion" → ¼-⅓ onion |
| Two measurements | 198 | Metric is the amount, the other stays in brackets | "115g (½ cup)" → 115 g (½ cup) |
| Counted item with a weight | (in above) | The count stays the amount | "½ avocado (~75g)" → ½ avocado (about 75 g) |
| Two amounts added | 8 | Shown as written, stored as one number | "½ cup + 1 tbsp" |
| Pack sizes | a few | Packs and size both kept | "4 x 5oz cans tuna" → 4 tins tuna (142 g each; 5 oz each) |
| Juice or zest of a fruit | 77 | The fruit, with juiced or zested as preparation | "Juice of 1/2 lime" → ½ lime, juiced |
| Measured juice or zest | - | Its own ingredient | "2 tbsp lime juice" → lime juice |
| Unit with no number | 10 | Stray unit removed, marked as a question | "g cinnamon" |
| Pounds, ounces, inches | - | Converted, original in brackets | "1 lb" → 454 g (1 lb) |
| Ounces of milk or stock | 3 | Read as fluid ounces | "32 oz veggie broth" → 946 ml (32 oz) |
| "a few tbsp" | 1 | Read as 3, original wording kept in the note | "a few tbsp breadcrumbs" |
| Typos | 5 | Corrected | "tosp" → tbsp, "pittec" → pitted |
| Homemade parts | - | Marked homemade | "quick pickled carrots and daikon, below" |
| Cooking instructions | - | Moved to the note | "roast at 425°F for 45 mins" |

## Rules worth knowing

- **Spoon amounts of plain "coriander", "thyme" and "oregano" are the dried spice.** Checked in
  context: each sits among other ground spices. Handfuls, sprigs and "fresh" are the herb.
- **"cloves" with no garlic is the spice.** "1 pepper" (a count) is a bell pepper; "½ tsp pepper"
  is black pepper.
- **0%, nonfat and fat-free Greek yoghurt are one ingredient**, separate from Greek yoghurt.
- **Plain "yoghurt" is kept apart from natural yoghurt**, because the recipe does not say.
- Boneless, skinless and lean are notes. Bone-in chicken thighs, mince, ground spices, frozen
  fruit and tinned fish are separate ingredients, because you buy or weigh them differently.
- Brand names are dropped unless the brand is the product (Biscoff, Kewpie, Nando's).
- Water used only to prepare something ("bloomed in 1/2 cup water") stays in the note.

## Where the names came from

`ingredient-mapping.csv` holds 1,297 wordings. `decided_by` is `previous` (an earlier hand-made
answer, rechecked against the original line and kept), `rule`, `ai`, or `saffron`.
**153 wordings differ from the earlier answer**, and `note` records each one. The usual reasons:

| Reason | Earlier | Now |
|---|---|---|
| Meaning had been lost | "lean ground turkey" → Lean Turkey | turkey mince, lean |
| Dried and fresh merged | "dried basil" → Basil | dried basil |
| Fragment | "0% fat Greek yoghurt" → Fat Greek Yoghurt | fat-free Greek yoghurt |
| Wrong item | "tomato sauce" → Ketchup | passata |
| Fruit recorded as its juice | "1 lemon" → Lemon Juice | lemon |
| Spelling or singular only | Dill Pickle, Gras-fed Collagen | gherkin, collagen |

The least certain calls have `confidence` = `low`: read those first if something looks wrong.

## Still open

- **One amount shared by two ingredients** (7 lines): Green Goddess Chicken Prep Mix, Crispy
  Tempeh Rice and Cucumber Salad, Vietnamese Noodles with Lemongrass Chicken, Thai Prawn Meatball
  Bowl, Pumpkin Candy Apple Salad, Vegan Blueberry Protein Pancakes, Sticky Toffee Date Oats.
- **Stray "g" with no number** (10 lines): Basic Oat Flour Pancakes, BBQ Chicken Stuffed Sweet
  Potatoes, 4 Ingredient Date Balls.
- **Two recipes have no ingredients at all**: Apple & Cinnamon Protein Porridge, Whole Roast Chicken.
- 32 rows have no background weight ("1 pack taco seasoning"). They stay blank rather than guessed.

## Limits

- Gram weights are typical figures for cost and macros, not measurements. A "handful" is 30 g
  whatever is in it, which is heavy for herbs.
- The person who wrote the rules also read the samples. The scripted checks are the independent part.
