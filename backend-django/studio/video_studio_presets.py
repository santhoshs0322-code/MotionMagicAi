"""Editorial shot lists for short, predefined videos."""

PRESETS = (
    ("birthday", "Birthday Wishes", "Open the card|A favorite memory|The birthday wish|A message from everyone|Signed with love"),
    ("birthday", "Birthday Story", "Once upon a birthday|A little adventure|Friends arrive|Make a wish|The next chapter"),
    ("birthday", "Birthday Party Invite", "You're invited|Meet the birthday star|Where to meet|Party plans|RSVP"),
    ("birthday", "Kids Birthday", "A colorful welcome|Meet the birthday star|Playtime|Cake time|Big birthday cheer"),
    ("celebration", "Anniversary", "How it started|A moment together|What we built|A wish for the future|Happy anniversary"),
    ("celebration", "Wedding Invitation", "Together at last|The couple|The date and venue|Join the celebration|RSVP"),
    ("celebration", "Congratulations", "The big news|The work behind it|A milestone reached|A personal message|What's next"),
    ("celebration", "Thank You", "A note of thanks|What you did|Why it mattered|A personal message|Thank you again"),
    ("training", "Safety Briefing", "Today's objective|Know the risk|The safe procedure|What to do in an emergency|Quick recap"),
    ("training", "Product Walkthrough", "The goal|Open the tool|Follow the steps|Check your result|Try it yourself"),
    ("training", "Quick Tutorial", "What you'll learn|Gather the essentials|First step|Final step|Practice"),
    ("training", "Team Playbook", "Team objective|Who owns what|How the work moves|Common questions|Next action"),
    ("corporate", "Company Update", "The headline|What's changing|Why it matters|What happens next|Where to ask"),
    ("corporate", "Product Launch", "The problem|Introducing the product|How it works|A reason to try it|Call to action"),
    ("corporate", "Service Explainer", "What customers need|The service|How it saves time|Proof point|Get started"),
    ("social", "Event Teaser", "The hook|Where it's happening|What to expect|Save the date|Get your spot"),
    ("social", "Weekly Recap", "This week in motion|The first highlight|A great moment|What we learned|Next week"),
)

SCRIPTS = (
    "Happy birthday! Here’s to your favorite people, the memories we made, and the good things still ahead. Wishing you a day that feels like you.",
    "Once upon a birthday, a little adventure turned into a big celebration. Friends showed up, candles lit up, and a new year of stories began.",
    "You’re invited to celebrate with us! Join us for games, music, and birthday cake. Let us know if you can make it.",
    "It’s your big day! Get ready to play, laugh, and blow out the candles. Everyone is here to cheer for you. Happy birthday!",
    "From the first hello to all our shared adventures, every year has given us something to remember. Here’s to what we build together next.",
    "We’re getting married, and we’d love to celebrate with you. Join us for the ceremony and a party with the people we love. Please let us know if you can come.",
    "Congratulations! We saw the time and care you put into this. Take a moment to enjoy what you’ve achieved before you start your next chapter.",
    "Thank you for showing up when it mattered. Your help made a real difference. We wanted you to know how much we appreciate it.",
    "Before you begin, check the work area, wear the required protection, and make sure you know the exit route. Stop and ask a supervisor if anything looks unsafe.",
    "Open the dashboard and choose a project. Add your first item, review its settings, and save. Check the project list to make sure your changes are there.",
    "Let’s learn one new skill together. Gather what you need, follow the first step, then try the last step yourself. Pause and repeat whenever you need.",
    "Here’s how we work together. Check who owns each task, share updates when work moves, and ask for help early. Refer to the playbook when you’re unsure.",
    "Here’s this week’s company update. A new process starts on Monday. Review the details with your team and send any questions to your manager before the change.",
    "Meet a simpler way to finish everyday work. Try the new product, see how it fits your routine, and tell us what would make it more useful to you.",
    "Need help getting started? We work with you to understand the job, agree on the next step, and keep you informed along the way. Contact us to learn more.",
    "Save the date. We’re bringing people together for an evening of ideas and conversation. Watch for the full schedule and reserve your spot.",
    "Here’s what happened this week. We finished our first milestone, learned what to improve, and set our next goal. See you next week for the next update.",
)


def additional_templates():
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
                (f"{title.lower().replace(' ', '-')}-{index + 1}", scene, (4, 5, 5, 6, 5)[index], index in (0, 4))
                for index, scene in enumerate(shots.split("|"))
            ),
        }
        for (category, title, shots), script in zip(PRESETS, SCRIPTS, strict=True)
    }
