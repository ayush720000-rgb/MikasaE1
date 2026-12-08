"""Curated text data for /puzzle riddles and Rapid Typing sentence generation."""

# answer | clue (after "I ") x4 ; every clue is true for the answer.
RIDDLE_RAW = """
clock|have a face but no eyes|have hands but cannot clap|tick all day long|tell people when to wake up
candle|get shorter as I give light|can be blown out by a breath|melt as I work|sit on top of a birthday cake
shadow|follow you everywhere in sunlight|disappear in the dark|copy your every move|am shortest at noon
egg|have no doors or windows|hold a golden treasure inside|can crack but never laugh|come from a hen
mirror|show your face but have no voice|repeat every move you make|am made of glass|hang on a wall
keyboard|have many keys but open no door|am pressed all day by typists|have a space but no room|sit in front of a screen
river|have a mouth but never speak|have a bed but never sleep|run without legs|flow toward the sea
sponge|am full of holes|can still hold water|clean dishes and bathtubs|soak up spills
needle|have an eye but cannot see|pull thread behind me|am sharp and thin|help tailors stitch clothes
map|show cities but have no buildings|show water but have no wet|help travellers find their way|can be folded into your pocket
stairs|go up and down but never move|have steps but no feet|connect one floor to another|are climbed every day
umbrella|keep you dry in the rain|open and close on command|have a handle and ribs|am left behind on buses
piano|have keys but open no locks|make music when pressed|have black and white keys|am played by a pianist
envelope|am sealed with a lick|carry letters across towns|wear a stamp|am opened by the person who gets me
towel|get wetter as I dry|hang in the bathroom|am used after a shower|am soft and fluffy
sun|rise in the east|give light and warmth|am the center of the solar system|am hidden by night
moon|change shape every month|shine at night|have craters on my face|pull the ocean tides
tooth|am white and hard|help you chew|am brushed twice a day|can fall out when you are young
boat|float on water|move with oars or sails|carry people across lakes|come back to a dock
cloud|float high in the sky|can be white or grey|bring rain|change shape as I drift
ice|am cold and hard|melt when it gets warm|float in your drink|am made from frozen water
bed|have legs but never walk|am used every night|have a pillow and a blanket|am found where people sleep
bell|make a ringing sound|hang in towers|am rung at school|am struck to be heard
shoe|come in pairs|am worn on your feet|have laces or straps|wear out when you walk a lot
book|have pages but am not a tree|have a spine but no bones|am read by many|can take you to faraway worlds
pencil|am sharpened to be useful|leave marks on paper|can be erased|am used in school
door|have a handle|swing on hinges|open to let you in|am shut when you leave
lock|keep things safe|have no use without a key|can be opened by a code|am found on doors
fan|move air but am not wind|spin round and round|cool a hot room|have blades
bridge|connect two sides|help you cross a river|can be made of steel|carry traffic above water
rain|fall but never get hurt|come from clouds|water the plants|make puddles
snowman|am built in winter|have a carrot nose|melt in the sun|wear a scarf
balloon|get bigger when you blow|float when filled with helium|can pop with a pin|show up at birthday parties
phone|ring and buzz|fit in your pocket|have a screen and apps|help you call friends
wallet|hold your money|fit in a pocket|carry cards|am often made of leather
mountain|have a peak but no head|am tall and rocky|get snow at the top|am climbed by adventurers
tree|have leaves but am not a book|have a trunk but no suitcase|give shade|grow from a seed
rainbow|appear after the rain|have seven colors|form an arc|vanish when the sky clears
whistle|make a sharp sound when you blow|am used by referees|hang from a lanyard|call dogs and teams
battery|store power|go inside remote controls|run out when I am used|have a plus and minus end
bus|carry many passengers|follow a route|stop at stops|have a driver
calendar|show the days|have twelve pages or months|help you plan dates|hang on the wall
pillow|am soft and fluffy|rest your head at night|go on a bed|am stuffed with feathers or foam
toothbrush|have bristles but no hair|clean your teeth|am used morning and night|stand in a cup
guitar|have strings but no puppet|am strummed by musicians|have a hollow body|make music with a pick
bubble|am round and shiny|pop when touched|float in the air|am made from soap
compass|always point north|help you find direction|have a needle|am carried by hikers
lamp|give light after dark|have a switch|sit on a desk|use a bulb
radio|play songs and news|have a dial or buttons for stations|need an antenna or batteries|talk without a mouth
ladder|have rungs but no walls|help people climb|lean against a wall|am used by painters and firefighters
fridge|keep food cold|have a door with a light inside|hum in the kitchen|store milk and eggs
spoon|am used for soup|have a bowl but cannot eat|sit next to a fork|stir your tea
coin|have two sides|am flipped to decide things|am made of metal|jingle in pockets
ruler|have inches and centimeters|help you draw straight lines|have numbers along my edge|am used in school
kite|fly without wings|am held by a string|need wind to rise|am flown by children on windy days
rope|am twisted from many strands|help people climb and tie|am pulled in tug of war|can be coiled up
flag|wave but have no hands|fly on a pole|show the colors of a country|rise in the morning at schools
button|hold a shirt together|have holes for thread|can be pushed to turn things on|come in many sizes
zipper|have teeth but cannot bite|close jackets and bags|have a small slider|go up and down
bottle|hold water|have a neck but no head|have a cap|can be recycled
glove|come in pairs|keep your hands warm|have fingers but no bones|am worn in winter
stamp|am stuck on letters|have a picture and a price|get licked sometimes|help mail travel
tire|am made of rubber|go round and round|am filled with air|help cars grip the road
iron|get hot to flatten clothes|have a flat metal base|remove wrinkles|plug into a wall
helmet|protect your head|am worn by cyclists|am hard on the outside|have a strap under the chin
lighthouse|stand by the sea|shine a beam at night|guide ships|am tall and narrow
honey|am made by bees|am sweet and sticky|come in jars|drip from a spoon
feather|am light and soft|grow on birds|float down slowly|was once used as a pen
pizza|am round and cut in slices|have cheese on top|come in a flat box|arrive hot at parties
scissors|have two blades|cut paper|am held with two fingers|am used in craft class
sock|come in pairs|hide in the wash|keep feet warm|go inside shoes
broom|have bristles|sweep floors|stand in corners|am ridden by witches in stories
telescope|make distant things look near|have lenses|help people see stars|stand on a tripod
"""

# ── Rapid Typing grammar (class-based so every sentence makes sense) ──────────
# subject class -> (singular nouns, matching predicate endings, 3rd-person present)
TYPING_CLASSES = {
    "person": (
        [
            "teacher",
            "farmer",
            "baker",
            "doctor",
            "traveler",
            "student",
            "neighbor",
            "musician",
            "painter",
            "gardener",
            "captain",
            "librarian",
        ],
        [
            "walks to work every morning",
            "reads quietly near the window",
            "waits patiently at the station",
            "shares a warm smile with everyone",
            "practices carefully before the big day",
            "carries a heavy bag up the hill",
            "listens closely to every question",
            "prepares a simple meal for the family",
            "works late to finish the plan",
            "dreams about a trip across the sea",
        ],
    ),
    "animal": (
        ["cat", "dog", "horse", "rabbit", "sparrow", "turtle", "fox", "owl", "puppy", "dolphin"],
        [
            "sleeps in the afternoon sun",
            "runs across the open field",
            "watches the road from the porch",
            "hides behind the old wooden fence",
            "drinks water from the cool stream",
            "waits for dinner by the kitchen door",
            "looks up at the bright full moon",
            "follows the children down the lane",
            "rests under the shade of a tree",
        ],
    ),
    "thing": (
        [
            "clock",
            "lantern",
            "bridge",
            "river",
            "window",
            "train",
            "kettle",
            "bicycle",
            "garden",
            "mountain",
            "bakery",
            "library",
        ],
        [
            "stays quiet through the night",
            "looks beautiful in the morning light",
            "has stood in this place for many years",
            "never fails to surprise the visitors",
            "holds more stories than anyone knows",
            "shines brightly after the heavy rain",
            "waits for someone to notice it",
            "helps everyone in the small town",
        ],
    ),
}

TYPING_ADJ_SIMPLE = [
    "old",
    "quiet",
    "happy",
    "tiny",
    "kind",
    "brave",
    "calm",
    "bright",
    "gentle",
    "busy",
    "clever",
    "friendly",
    "cozy",
    "sleepy",
    "cheerful",
]

# Easy: lowercase, no punctuation, short
TYPING_EASY = [
    "the {adj} {n} is here",
    "i can see a {adj} {n}",
    "we like the {adj} {n}",
    "my {adj} {n} is near",
    "look at that {adj} {n}",
    "the {n} is very {adj}",
    "a {adj} {n} sits by us",
    "they saw the {adj} {n} today",
    "can you find the {n}",
    "that {n} looks so {adj}",
    "we {v} every day",
    "you can {v} with me",
]
TYPING_EASY_VERBS = ["run", "play", "jump", "read", "sing", "walk", "swim", "dance", "cook", "smile", "learn", "draw"]
TYPING_EASY_NOUNS = [
    "cat",
    "dog",
    "sun",
    "moon",
    "tree",
    "bird",
    "fish",
    "book",
    "ball",
    "boat",
    "house",
    "road",
    "star",
    "cake",
    "bell",
    "lamp",
    "frog",
    "duck",
    "farm",
    "kite",
]

# Hard-mode connectors (clause1 ... clause2)
TYPING_HARD_OPENERS = ["Although", "Because", "While", "Whenever", "Even though", "After"]
TYPING_HARD_TAILS = [
    "everyone agrees that patience matters most",
    "the plan still feels worth every effort",
    "nobody forgets the lesson it teaches us",
    "the whole town gathers to celebrate",
    "we keep moving forward with steady hope",
    "the answer arrives exactly when we need it",
    "a small act of kindness changes the whole day",
    "careful practice slowly turns into real skill",
]
TYPING_HARD_ENDINGS = [".", ".", ".", "!", "."]
