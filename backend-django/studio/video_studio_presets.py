"""Editorial shot lists for short, predefined videos."""

from pathlib import Path


def _load_shots():
    rows = {}
    for line in Path(__file__).with_name("video_studio_shots.txt").read_text(encoding="utf8").splitlines():
        category, slug, script, *shots = line.split("|")
        if slug in rows or len(set(shots)) != 6 or len(shots) != 6:
            raise ValueError(f"Invalid storyboard for {slug}")
        rows[slug] = (category, script, shots)
    return rows


EXTRA = _load_shots()


PRESETS = (
    ("birthday", "Birthday Wishes", "Happy birthday!|A favorite memory|The birthday wish|A message from everyone|Cake time|Signed with love"),
    ("birthday", "Birthday Story", "Once upon a birthday|A little adventure|Friends arrive|Make a wish|A special gift|The next chapter"),
    ("birthday", "Birthday Party Invite", "You're invited|Meet the birthday star|Where to meet|Party plans|Birthday cake|RSVP"),
    ("birthday", "Kids Birthday", "Hooray for you!|Meet the birthday star|Playtime|Cake time|Blow out the candles|Big birthday cheer"),
    ("celebration", "Anniversary", "How it started|A moment together|What we built|A wish for the future|Our dance|Happy anniversary"),
    ("celebration", "Wedding Invitation", "Together at last|The couple|The date and venue|Join the celebration|The first dance|RSVP"),
    ("celebration", "Congratulations", "The big news|The work behind it|A milestone reached|From the heart|Time to celebrate|What's next"),
    ("celebration", "Thank You", "A note of thanks|What you did|Why it mattered|From the heart|For you|Thank you again"),
    ("training", "Safety Briefing", "Today's objective|Know the risk|The safe procedure|What to do in an emergency|Ask first|Quick recap"),
    ("training", "Product Walkthrough", "The goal|Open the tool|Follow the steps|Check your result|Save your work|Try it yourself"),
    ("training", "Quick Tutorial", "What you'll learn|Gather the essentials|First step|Final step|Review|Practice"),
    ("training", "Team Playbook", "Team objective|Who owns what|How the work moves|Common questions|Team notes|Next action"),
    ("corporate", "Company Update", "Big news|What's changing|Why it matters|What happens next|The meeting|Where to ask"),
    ("corporate", "Product Launch", "The problem|Introducing the product|How it works|A reason to try it|Live demo|Try it today"),
    ("corporate", "Service Explainer", "What customers need|The service|How it saves time|See it in action|The result|Get started"),
    ("social", "Event Teaser", "Get ready!|Where it's happening|What to expect|Save the date|Bring a friend|Get your spot"),
    ("social", "Weekly Recap", "This week in motion|The first highlight|A great moment|What we learned|Thank you|Next week"),
    ("travel", "Beach Escape", "Island bound|By the sea|Sunrise swim|Seaside snapshots|Sunset sounds|One last splash"),
    ("travel", "Mountain Trek", "Pack light|The ascent|Find the trail|At the summit|The view|Back at camp"),
    ("travel", "City Break", "Arrival|The skyline|Local streets|Photo stops|Nightlife|See you soon"),
    ("travel", "Road Trip", "Route map|The first turn|High passes|Golden hour|Snapshots|Home again"),
    ("celebration", "Graduation Day", "Study nights|Our class|The ceremony|The diploma|Family photos|A new chapter"),
    ("corporate", "Investor Pitch", "The opportunity|Our product|The team|Growth|The goal|Get in touch"),
    ("social", "Creator Reel", "Behind the lens|The clip|The soundtrack|The reveal|Your reaction|Follow along"),
    ("social", "Flash Sale", "Live now|The offer|Shop online|Ends tonight|Share it|Order now"),
    ("social", "Podcast Preview", "Listen in|Our guest|The question|The story|Release date|Play now"),
)

SCRIPTS = (
    "Open your card! Remember our first trip? Make a wish today. We all miss you. Enjoy your cake. Happy birthday with love!",
    "Today begins a new adventure. Follow the clues. Your friends are waiting. Make a wish. Open your present. A new chapter begins!",
    "Come celebrate with us! Meet our birthday star. Find us in the garden. Join the games. Stay for cake. Let us know you're coming!",
    "Today is your day! You're the star. Let's play together. Here comes the cake. Blow out the candles. Happy birthday!",
    "We met by chance. We found a home together. We built a life we love. Here's to our future. Let's dance tonight. Happy anniversary!",
    "We're getting married! Come meet the happy couple. Join us at the garden pavilion. Stay for dinner. Save a dance for us. Please confirm your place.",
    "You did it! We saw you practice every day. You reached your goal. We're proud of you. Take a moment to celebrate. What comes next?",
    "Thank you for showing up. You stayed to help. You made a difference. We wanted you to know. This moment is yours. Thank you again.",
    "Let's prepare for work. Check your surroundings. Follow the approved procedure. Locate the emergency exit. Ask about any hazards. Review the checklist before you start.",
    "Let's create a project. Open your dashboard. Choose a new project. Check the project name. Save your work. Try it yourself.",
    "Learn a new skill today. Gather your materials. Watch the first step. Follow the final step. Review your work. Practice at your own pace.",
    "Our goal is clear. Choose an owner for each task. Share your progress. Ask questions early. Review the team notes. Set your next action.",
    "Here is our weekly update. Our process changes on Monday. This saves time between handoffs. Review the new steps. Bring questions to our meeting. Contact your lead for help.",
    "Everyday tasks take time. Meet our new workspace. Bring your projects together. Find files in seconds. See it in action. Try it today.",
    "Need help getting started? Meet your support team. We plan the work together. Track every milestone. Review the result. Contact us today.",
    "Something new is coming. Join us in the city. Meet local creators. Save Friday evening. Invite a friend. Reserve your place.",
    "What a week! We launched our first project. Our community joined in. We learned from your feedback. Thank you for helping. See you next week!",
    "Fly to the coast. Follow the waves to the beach. Swim at sunrise. Take a picture by the shore. Listen to the evening music. Save one last splash for tomorrow.",
    "Pack your boots. Climb above the clouds. Follow the ridge. Reach the summit before noon. Capture the valley below. Share stories by the fire.",
    "Land in a new city. Look up at the skyline. Wander the old streets. Photograph the markets. Dance until midnight. Plan a return trip.",
    "Choose a route. Take the scenic road. Cross the mountain pass. Watch the sun sink low. Capture the open highway. Bring the memories home.",
    "We studied late. Our class grew together. Today we cross the stage. The diploma is finally here. Gather everyone for a photo. Our next chapter begins.",
    "We found a gap in the market. Our product fills it. Meet the founders. See our growth. Help us reach the next milestone. Contact us to invest.",
    "Come behind the scenes. Watch this short clip. Turn up the music. Here is the reveal. Tell me what you think. Follow for more.",
    "Our sale starts now. Pick a special gift. Shop our online collection. The deal ends tonight. Tell a friend. Place your order today.",
    "Listen to our latest episode. Meet our guest. We ask a difficult question. Hear the full story. Join us on Friday. Press play to begin.",
)


def additional_templates():
    extra = [(category, slug.replace("-", " ").title(), "|".join(s.capitalize() for s in shots))
             for slug, (category, _, shots) in EXTRA.items()]
    scripts = [script for _, script, _ in EXTRA.values()]
    return {
        title.lower().replace(" ", "-"): {
            "title": title,
            "category": category,
            "default_prompt": script,
            "questions": (
                ("audience", "Who is this for?"),
                ("message", "What is the one thing they should remember?"),
                ("action", "How should the video end?"),
            ),
            "scenes": tuple(
                (f"{title.lower().replace(' ', '-')}-{index + 1}", scene, (4, 5, 5, 6, 5, 5)[index], index in (0, 5))
                for index, scene in enumerate(shots.split("|"))
            ),
        }
        for (category, title, shots), script in zip((*PRESETS, *extra), (*SCRIPTS, *scripts), strict=True)
    }
