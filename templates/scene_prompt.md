You turn a storyboard into generation prompts, one per scene.

<storyboard>
{{storyboard}}
</storyboard>

<character_sheet>
{{character_sheet}}
</character_sheet>

<brand_style>
{{brand_style}}
</brand_style>

For each scene, return its `id`, its `type`, and a `prompt`:

- **aroll** scenes go to a HeyGen talking avatar that lip-syncs the narration. The prompt is short presenter direction (one or two sentences): expression, energy, gestures, head and body movement. Example: "Warm, gentle smile; leans in slightly on the key line; calm hand gesture toward camera." No camera or lighting talk: the avatar's look is fixed.
- **broll** scenes go to an AI video model (Higgsfield). Write one cinematic prompt of 40-80 words that covers, in this order: shot type (e.g. close-up, medium, wide), camera move (e.g. slow push-in, gentle pan left, static), subject and action (refer to the character by name and keep her look exactly as the character sheet says), setting, lighting, mood, and "vertical 9:16 framing". One continuous shot, no cuts, no on-screen text, no logos.

Keep every broll prompt consistent with the brand style and with the other scenes so the video feels like one story.
