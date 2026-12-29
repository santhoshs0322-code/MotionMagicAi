# Web footage and scene titles

[Play the six-category preview](category-preview.mp4)

The preview uses manually selected stock footage, sample names and the local score. Each example is three seconds. The Windows preview uses Georgia and Arial. The worker uses DejaVu. The three example people and business names are fictional.

## Internal testing

Add MOTION_AI_PEXELS_API_KEY to the worker environment to enable video search. Leave it empty to use the existing local media. Keep the existing Studio tester and export gates in place. No migration or scheduled process is required. Configure the existing OpenAI story settings for AI-written scripts and titles. Without a plan, custom script sentences supply short headings and unfilled scenes keep preset headings.

The worker sends controlled keywords and orientation to [Pexels](https://www.pexels.com/api/documentation/). It caches search metadata, excludes repeated video IDs in one export, and uses temporary MP4s during assembly. Review generated results before a wider rollout. Search results can be inaccurate and are not manually moderated. See the [Pexels license](https://www.pexels.com/license/). Stock people should not be presented as endorsing products.

## Preview sources

- [Travel](https://www.pexels.com/video/aerial-footage-of-a-beach-7108810/)
- [Birthday](https://www.pexels.com/video/a-young-woman-blowing-candles-on-a-small-birthday-cake-16455384/)
- [Corporate](https://www.pexels.com/video/office-team-having-meeting-in-the-conference-room-7989417/)
- [Training](https://www.pexels.com/video/woman-wearing-safety-work-helmet-while-writing-7817165/)
- [Celebration](https://www.pexels.com/video/a-woman-is-arranging-flowers-on-a-table-20406178/)
- [Social](https://www.pexels.com/video/a-female-host-recording-a-podcast-6948555/)

## Pixabay and the expanded catalogue

The catalogue now has 20 presets per category, each with six scene cues. These are editable inputs to the renderer, not 720 bundled movies. Local animations can be reused across presets.

Set MOTION_AI_PIXABAY_API_KEY in the backend environment for both API and worker. Keep it out of client builds and Git. Leave MOTION_AI_PEXELS_API_KEY blank if you only use Pixabay. Recreate the API and worker containers after an environment change. No database migration or scheduled task is required. Rebuild Android to include its new picker. The Studio tester restrictions still apply.

1. On Android or web, open AI Video, choose a category and analyse an idea.
2. Open Video backgrounds on Android or Choose video backgrounds on web. Enter keywords and press Search Pixabay. The app sends the search terms to Pixabay. Thumbnails load from its CDN.
3. Select clips in scene order. Press Review creation. Selection tokens are account-specific and expire after an hour. The quote stores server-validated CDN links for the worker.
4. Confirm the displayed cost to generate. Unassigned scenes use Pexels if configured and available, then local media. If a selected clip cannot be downloaded or decoded, its scene uses local media.

The API caches searches for 24 hours and limits provider requests. The picker does not run automated searches. See the [Pixabay API documentation](https://pixabay.com/api/docs/). Test an actual search, thumbnail display and final export on a tester account after key activation.
