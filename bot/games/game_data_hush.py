"""Curated Word Hush puzzles: word | category | clue1 | clue2 | clue3 (vague -> specific)."""

HUSH_RAW = {
    "easy": """
moon|Space|It appears in the night sky.|It changes shape over a month.|Astronauts have walked on it.
rain|Weather|Water falls from above.|You may need an umbrella for it.|It comes from clouds.
bread|Food|Often eaten at breakfast.|It is baked from dough.|You make toast from slices of it.
tree|Nature|It grows in forests and parks.|It has branches and leaves.|Birds often build nests in it.
fish|Animals|It lives underwater.|It breathes through gills.|It swims with fins.
book|Objects|You can read it.|It has pages and a cover.|A library is full of them.
shoe|Clothing|You wear it on your feet.|It usually comes in pairs.|Laces often hold it on.
bell|Objects|It makes a ringing sound.|Schools and temples use it.|A cat might wear a tiny one.
cake|Food|It is a sweet treat.|Candles are put on it at parties.|It is baked and often has icing.
lamp|Home|It gives light.|It sits on a desk or table.|You switch it on in the dark.
frog|Animals|It jumps and lives near water.|It starts life as a tadpole.|It says ribbit in cartoons.
hand|Body|You have two of them.|It has five fingers.|You wave with it.
door|Home|You open and close it.|It has a handle or knob.|It separates a room from outside.
milk|Food|A white drink.|Cows give it.|Often poured over cereal.
star|Space|It twinkles at night.|The sun is one of them.|Wish upon one, they say.
ship|Vehicles|It travels on the sea.|A captain steers it.|Much larger than a boat.
clock|Objects|It tells you something all day.|It has hands or digits.|It ticks.
chair|Home|You sit on it.|It usually has four legs.|Found around a dining table.
horse|Animals|People ride it.|It gallops.|It wears shoes made of iron.
pizza|Food|A popular dish worldwide.|It is round and cut into slices.|Cheese and tomato sauce top it.
phone|Tech|You carry it everywhere.|You call and text with it.|It has a screen and apps.
beach|Places|Sand and waves are here.|People go there on holiday.|You can build castles here.
apple|Food|A common fruit.|It can be red or green.|One a day keeps the doctor away.
bird|Animals|It has feathers.|Most can fly.|It lays eggs in a nest.
snow|Weather|It is cold and white.|It falls in winter.|You can make a man from it.
key|Objects|It is small and metal.|It opens locks.|You keep it on a ring.
sun|Space|It rises every morning.|It gives light and heat.|Earth orbits around it.
duck|Animals|It swims on ponds.|It has a flat bill.|It says quack.
boat|Vehicles|It floats on water.|It may have oars or a sail.|Smaller than a ship.
cup|Home|You drink from it.|It often has a handle.|Tea or coffee goes inside.
ball|Sports|It is round.|Players kick, throw or hit it.|Bounces when dropped.
road|Places|Cars drive on it.|It connects towns.|Lines are painted along it.
sock|Clothing|You wear it inside shoes.|It is soft and often lost in the wash.|It comes in pairs.
nest|Nature|Birds make it.|It is made of twigs.|Eggs are kept in it.
cloud|Weather|It floats in the sky.|It can be white or grey.|Rain falls from it.
tiger|Animals|A big wild cat.|It has orange fur with dark lines.|It roars in the jungle.
pen|Objects|You write with it.|It contains ink.|It has a cap or a click.
bed|Home|You sleep on it.|It has a mattress.|Pillows go on top.
farm|Places|Animals and crops are here.|A person who grows crops works here.|Tractors are used here.
kite|Objects|It flies on a string.|Wind lifts it.|Children fly it on windy days.
""",
    "medium": """
library|Places|A quiet place.|You can borrow things here.|It is full of books.
volcano|Nature|A powerful natural feature.|It can erupt.|Hot lava flows from it.
bicycle|Vehicles|It has two wheels.|You move it by pedalling.|It has handlebars and a chain.
rainbow|Weather|It appears after rain.|It has many colors.|It forms an arc in the sky.
pyramid|Places|An ancient structure.|It has a triangular shape.|Famous ones stand in Egypt.
compass|Objects|A tool for travellers.|It has a magnetic needle.|It always points north.
dolphin|Animals|A clever sea animal.|It is a mammal, not a fish.|It leaps and makes clicking sounds.
blanket|Home|It keeps you warm.|You find it on beds.|You pull it up at night.
journey|Travel|It involves going somewhere.|It can be long or short.|A trip from one place to another.
penguin|Animals|A bird that cannot fly.|It lives in cold regions.|It waddles on ice.
thunder|Weather|A loud sound.|It follows lightning.|It rumbles across the sky.
teacher|Jobs|A person at school.|They help students learn.|They stand at the front of the class.
garden|Places|An outdoor space.|Flowers and plants grow here.|You water it regularly.
puzzle|Games|It challenges your mind.|It has pieces or clues.|You solve it.
kitchen|Home|A room in the house.|Food is prepared here.|It has a stove and a sink.
passport|Travel|A small document.|You show it at borders.|It carries your photo and stamps.
lantern|Objects|A portable light.|It often hangs from a handle.|Festivals use paper ones.
mountain|Nature|A huge landform.|Its top may be covered in snow.|Climbers try to reach its peak.
harvest|Farm|A time of year.|Farmers do it.|Crops are gathered.
umbrella|Objects|It protects you.|You open and close it.|It keeps rain off your head.
cinema|Places|You go for entertainment.|The room is dark with a big screen.|Popcorn is sold at the entrance.
elephant|Animals|The largest land animal.|It has big ears and tusks.|It sprays water with its trunk.
festival|Culture|A special occasion.|People celebrate together.|Lights, food and music are common.
firefly|Animals|A small insect.|It appears on summer nights.|Its tail glows.
network|Tech|A connected system.|Computers share data through it.|Wi-Fi is one kind.
sandwich|Food|A quick meal.|It has two outer parts.|Fillings go between slices of bread.
treasure|Adventure|Pirates look for it.|It is valuable and hidden.|A map marks where it is buried.
airport|Places|Travellers gather here.|You check in and board here.|Planes take off and land here.
backpack|Objects|You carry it.|Students use it for books.|It has straps for your shoulders.
orchestra|Music|A big group.|Many musicians play together.|A conductor leads it.
history|School|A school subject.|It studies the past.|Dates, kings and wars are part of it.
monsoon|Weather|A seasonal event.|It brings heavy rain.|Farmers in South Asia wait for it.
astronaut|Jobs|A person with a rare job.|They train for years.|They travel into space.
postman|Jobs|A person who works outdoors.|They walk or ride a route.|They bring letters to your door.
lighthouse|Places|A tall building by the sea.|It guides travellers.|Its beam warns ships.
chocolate|Food|A favourite sweet.|It is made from cocoa.|It melts in your hand.
sunrise|Nature|A daily event.|It happens in the morning.|The sun appears on the horizon.
whisper|Sound|A way of speaking.|It is very quiet.|You use it so others do not hear.
magnet|Science|It attracts certain metals.|It has two poles.|It sticks to a fridge.
carnival|Culture|A lively event.|There are rides and games.|Costumes and parades are common.
""",
    "hard": """
architect|Jobs|A professional with a creative job.|They work with measurements and plans.|They design buildings.
telescope|Science|A scientific instrument.|It makes distant things look closer.|Astronomers study stars with it.
hurricane|Weather|A destructive event.|It forms over warm oceans.|Strong winds and heavy rain circle its eye.
democracy|Civics|A system of government.|Citizens take part in it.|People vote to choose leaders.
chameleon|Animals|A remarkable reptile.|It has swivelling eyes.|It changes color.
symphony|Music|A grand composition.|It has several movements.|An orchestra performs it.
volunteer|People|Someone who helps.|They give their time.|They work without being paid.
astronomy|Science|A field of study.|It looks beyond Earth.|It studies planets, stars and galaxies.
labyrinth|Places|A confusing structure.|It has winding paths.|It is hard to find the way out.
ecosystem|Science|A natural community.|Living things depend on each other.|Plants, animals and climate form it.
vocabulary|Language|Related to words.|You grow it by reading.|The set of words a person knows.
adventure|Stories|An exciting experience.|It may involve risk.|Heroes in stories go on one.
wilderness|Nature|A wild region.|Few people live there.|Untouched land far from cities.
inventor|People|A creative thinker.|They make new things.|Edison is a famous one.
pharmacy|Places|A shop connected to health.|A trained person works behind the counter.|You buy medicine here.
silhouette|Art|An outline.|It looks dark against a bright background.|A shadow-like shape of a person or object.
generosity|Qualities|A good quality.|It involves giving.|Sharing freely without expecting anything.
blueprint|Design|A detailed plan.|Builders follow it.|A technical drawing of a structure.
navigator|Jobs|A guide.|They read maps or screens.|They help drivers or pilots find the route.
earthquake|Nature|A sudden event.|The ground moves.|Scientists measure it on a Richter scale.
scientist|Jobs|A curious professional.|They run experiments.|They work in labs and test ideas.
photograph|Art|It preserves a moment.|You take it with a camera.|It can be printed and framed.
gymnastics|Sports|A sport of skill.|Athletes flip and balance.|Events include the beam and floor routine.
vegetable|Food|A healthy part of a meal.|Carrots and spinach are examples.|It often grows in a garden and is green.
mysterious|Descriptive|A describing word.|Something not easily explained.|Strange and full of secrets.
enthusiasm|Feelings|A strong feeling.|It makes people energetic.|Great excitement for something.
caterpillar|Animals|A small creature.|It eats lots of leaves.|It becomes a butterfly.
landscape|Nature|A wide view.|Painters often capture it.|The scenery of a region.
temperature|Science|A measurement.|A thermometer shows it.|How hot or cold something is.
celebration|Events|A happy occasion.|Friends and family come together.|A party for a special event.
pineapple|Food|A tropical fruit.|It has a spiky skin.|Its top looks like a crown of leaves.
parachute|Objects|An item for safety.|It opens in the air.|A skydiver wears it.
jellyfish|Animals|A sea creature.|It has no bones.|Its tentacles can sting.
nightingale|Animals|A famous songbird.|Poets often mention it.|It sings beautifully at night.
dictionary|Books|A reference book.|Entries are in alphabetical order.|You look up meanings in it.
lightning|Weather|A natural flash.|It can strike tall objects.|It comes before thunder.
carpenter|Jobs|A skilled worker.|They use saws and hammers.|They build and repair things made of wood.
submarine|Vehicles|A special vessel.|It travels beneath the surface.|It has a periscope.
waterfall|Nature|A spectacular sight.|Water pours down.|Niagara is a famous one.
passenger|People|A traveller.|They do not drive or fly.|They ride in a train, bus or plane.
microscope|Science|A tool for scientists.|It makes tiny things look bigger.|You look through a lens at cells.
""",
}


def _parse(raw: dict[str, str]) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for diff, block in raw.items():
        seen, entries = set(), []
        for line in block.strip().splitlines():
            parts = [p.strip() for p in line.split("|")]
            if len(parts) != 5:
                continue
            word, category, *clues = parts
            word = word.lower()
            if word in seen:
                continue
            seen.add(word)
            entries.append({"word": word, "category": category, "clues": clues})
        out[diff] = entries
    return out


HUSH_EXTRA = {
    "easy": """
lion|Animals|A big wild cat.|The male has a mane.|Called the king of the jungle.
rose|Nature|A garden flower.|It has thorns on its stem.|Often red and given on Valentine's Day.
wolf|Animals|A wild animal.|It lives in packs.|It howls at the moon.
leaf|Nature|A part of a plant.|It is usually green.|It falls from trees in autumn.
sand|Nature|You find it at the beach.|It is made of tiny grains.|You build castles with it.
gold|Materials|A shiny metal.|It is precious.|Winners get a medal made of it.
rice|Food|A common food grain.|It is white or brown.|Often eaten with curry.
tent|Objects|You sleep in it outdoors.|It is made of cloth and poles.|Campers set it up.
soap|Home|It helps you get clean.|It makes bubbles.|You wash your hands with it.
desk|Home|A piece of furniture.|Students work at it.|It has a flat top and drawers.
coat|Clothing|You wear it in cold weather.|It has sleeves and buttons.|Heavier than a shirt.
nose|Body|It is on your face.|It helps you smell.|It sits above your mouth.
goat|Animals|A farm animal.|It has horns and a beard.|It says meh.
drum|Music|An instrument you hit.|It is round and makes a beat.|Played with sticks.
ring|Objects|Worn on a finger.|It is a small circle.|A wedding has two of them.
wind|Weather|You feel it but cannot see it.|It moves leaves and kites.|Air in motion.
hat|Clothing|You wear it on your head.|It shades you from the sun.|A cap is one kind.
pie|Food|A baked dessert.|It has a crust.|Apple is a popular kind.
jam|Food|A sweet spread.|It is made from fruit.|You put it on toast.
bus|Vehicles|A large road vehicle.|It carries many passengers.|It halts at designated stops.
fork|Home|You eat with it.|It has prongs.|It sits next to a knife.
plate|Home|You eat food from it.|It is flat and round.|Dinner is served on it.
comb|Objects|You use it for your hair.|It has many teeth.|It makes hair tidy.
bear|Animals|A large furry animal.|It sleeps through winter.|It likes honey in stories.
crab|Animals|A sea creature.|It walks sideways.|It has two claws.
whale|Animals|The biggest animal in the sea.|It is a mammal.|It sprays water from its blowhole.
bank|Places|A place for money.|You can save and withdraw there.|It has a vault and tellers.
ant|Animals|A tiny insect.|It lives in a colony.|It can carry things much bigger than itself.
egg|Food|It comes from a hen.|It has a shell and a yolk.|You can boil or fry it.
owl|Animals|A bird of the night.|It has big round eyes.|It hoots.
""",
    "medium": """
museum|Places|A place to learn.|Old and important things are displayed.|You walk through galleries and exhibits.
bakery|Places|A shop that smells wonderful.|It opens early in the morning.|Bread and cakes are made here.
pirate|People|A character in adventure stories.|They sail the seas.|They often wear an eye patch.
castle|Places|A large old building.|Kings and queens lived in one.|It has towers and thick walls.
dragon|Fantasy|A creature from stories.|It has wings and scales.|It breathes fire.
jungle|Nature|A thick wild forest.|It is hot and wet.|Monkeys and parrots live there.
desert|Nature|A very dry place.|It gets little rain.|Camels cross it.
tunnel|Places|A passage.|It goes through a hill or under water.|Trains and cars drive through it.
bridge|Places|A structure for crossing.|It spans a river or road.|Cars and people walk over it.
ticket|Objects|A small piece of paper.|It lets you enter.|You show it at a concert or on a train.
pillow|Home|It is soft.|You rest your head on it.|It goes on the bed.
scooter|Vehicles|A small vehicle.|It has two small wheels and a handle.|You push off with one foot.
tractor|Vehicles|A strong vehicle.|It has huge back wheels.|Farmers use it in fields.
sailor|Jobs|A person who works on the water.|They travel on ships.|They wear a cap with a stripe.
cactus|Nature|A plant of dry lands.|It stores water.|It has sharp spines.
rocket|Vehicles|It travels very fast.|It burns fuel.|It carries satellites into space.
planet|Space|A huge object in space.|Earth is one.|It orbits a star.
island|Nature|A piece of land.|Water surrounds it.|People get there by boat.
anchor|Objects|A heavy object.|It is dropped from a ship.|It keeps a boat from drifting.
jacket|Clothing|A piece of clothing.|It has sleeves and a zip.|You wear it over a shirt.
market|Places|A busy place.|People buy and sell here.|Vegetables are sold at stalls.
guitar|Music|A string instrument.|It has six strings.|You strum it.
violin|Music|A string instrument.|It is held under the chin.|A bow is drawn across it.
giraffe|Animals|A tall animal.|It has spots.|It eats leaves from tall trees.
camera|Tech|It captures memories.|It has a lens.|You press a button to take a picture.
bubble|Science|It floats and shimmers.|It is round and fragile.|Soap makes it, and it pops.
cookie|Food|A baked treat.|It is small and round.|Chocolate chips are a favorite.
whistle|Sound|It makes a sharp sound.|You blow into it.|A referee uses one.
parrot|Animals|A colorful bird.|It can copy human speech.|Pirates are shown with one on a shoulder.
cobra|Animals|A dangerous snake.|It can spread a wide hood.|Snake charmers are often shown with one.
""",
    "hard": """
crocodile|Animals|A large reptile.|It lives in rivers and swamps.|It has powerful jaws and green scaly skin.
skyscraper|Places|A very tall building.|Big cities have many.|It seems to touch the clouds.
kaleidoscope|Objects|A toy with a tube.|Turning it changes the view.|It shows colorful shifting patterns.
thermometer|Science|A measuring tool.|It has numbers.|It shows how hot or cold something is.
hummingbird|Animals|A tiny bird.|Its wings beat very fast.|It hovers to drink nectar.
escalator|Places|Found in malls and stations.|It moves on its own.|It carries people up and down.
microphone|Tech|A tool for voices.|Singers hold it.|It makes sound louder through speakers.
trampoline|Sports|A bouncy surface.|Children jump on it.|It has springs and a mat.
boomerang|Objects|A thrown object.|It is curved.|It comes back to the thrower.
avalanche|Nature|A dangerous event.|It happens on mountains.|A mass of snow slides down.
blacksmith|Jobs|A craftsperson.|They work with fire and metal.|They hammer iron on an anvil.
cheesecake|Food|A sweet dessert.|It has a biscuit base.|The creamy filling is made from soft cheese.
dinosaur|Animals|A creature of the past.|It is extinct.|Fossils of the T-Rex are in museums.
spaceship|Vehicles|A craft for explorers.|It leaves the planet.|Astronauts travel in it.
scarecrow|Objects|It stands in a field.|It looks like a person made of straw.|It keeps birds away from crops.
snowflake|Weather|A tiny winter wonder.|No two are the same.|It falls from clouds and melts on your hand.
butterfly|Animals|An insect with colorful wings.|It starts as a caterpillar.|It visits flowers.
rhinoceros|Animals|A huge animal.|It has thick skin.|It has a horn on its nose.
strawberry|Food|A small red fruit.|It has seeds on the outside.|Often served with cream.
watermelon|Food|A big summer fruit.|It is green outside and red inside.|It has black seeds and is very juicy.
grasshopper|Animals|A small insect.|It lives in fields.|It jumps far and chirps.
telephone|Tech|A device for talking.|It lets you speak to someone far away.|It rings when someone calls.
helicopter|Vehicles|It flies.|It has no wings like a plane.|Spinning blades lift it up.
fireworks|Events|They light up the night.|They are loud and colorful.|People watch them on festival nights.
tarantula|Animals|A large hairy creature.|It has eight legs.|It is a spider.
windmill|Places|A structure with blades.|The breeze turns it.|It grinds grain or makes power.
scoreboard|Sports|Found in stadiums.|It shows numbers.|It tells who is winning the match.
sunflower|Nature|A tall garden plant.|It is yellow.|Its big head follows the light.
moonlight|Nature|A soft glow.|It appears after dark.|It is sunlight reflected from the night sky.
chandelier|Home|A hanging decoration.|It holds many lights.|It sparkles from a high ceiling.
""",
}
for _d, _block in HUSH_EXTRA.items():
    HUSH_RAW[_d] = HUSH_RAW[_d].rstrip() + "\n" + _block.strip() + "\n"


HUSH_MORE = {
    "easy": """
tooth|Body|You have many in your mouth.|A dentist checks it.|You brush it twice a day.
foot|Body|It is at the end of your leg.|You have two of them.|Socks cover it.
hair|Body|It grows on your head.|You comb or brush it.|A barber trims it.
sheep|Animals|A farm animal covered in wool.|It says baa.|A shepherd looks after a flock of them.
cow|Animals|A large farm animal.|It says moo.|It gives us milk.
pig|Animals|A farm animal.|It likes rolling in mud.|It says oink.
kitten|Animals|A very young pet.|It purrs when happy.|It loves chasing mice.
dog|Animals|People call it man's best friend.|It wags its tail.|It barks at strangers.
monkey|Animals|It swings through trees.|It loves bananas.|A clever primate.
zebra|Animals|An African animal.|It has black and white stripes.|It looks like a small horse.
camel|Animals|It lives in deserts.|It has humps on its back.|It can go many days without water.
shark|Animals|A fierce ocean fish.|It has rows of sharp teeth.|Its fin cuts the water in scary movies.
snake|Animals|It has no legs.|It slithers along the ground.|Some can hiss and bite.
bee|Animals|A buzzing insect.|It lives in a hive.|It makes honey.
carrot|Food|A crunchy vegetable.|It is usually orange.|Rabbits love it.
potato|Food|A vegetable that grows underground.|It can be mashed or fried.|Chips are made from it.
onion|Food|A vegetable with layers.|Cutting it can make you cry.|It adds flavor to many dishes.
honey|Food|A sweet golden food.|Bees make it.|You spread it on toast.
sugar|Food|It makes things sweet.|It comes as white crystals.|You stir a spoon of it into tea.
salt|Food|A seasoning in every kitchen.|It comes as white crystals.|The sea is full of it.
juice|Food|A drink made from fruit.|Oranges are squeezed to get it.|It is often served at breakfast.
soup|Food|A warm meal in a bowl.|You eat it with a spoon.|Tomato is a popular kind.
banana|Food|A yellow fruit.|You peel it before eating.|Monkeys are said to love it.
grape|Food|A small round fruit.|It grows in bunches.|Wine is made from it.
lemon|Food|A sour yellow fruit.|It is squeezed into a cool summer drink.|It makes your face scrunch up.
mango|Food|A sweet tropical fruit.|It has a big stone inside.|It is called the king of fruits in India.
orange|Food|A round citrus fruit.|Its name is also a color.|You can squeeze it for juice.
pear|Food|A fruit that is narrow at the top.|It is green or yellow.|It is wider at the bottom.
table|Home|Furniture with a flat top.|Meals are served on it.|It often has four legs.
sofa|Home|A comfortable seat for several people.|It sits in the living room.|You relax and watch TV on it.
mirror|Home|You see yourself in it.|It is made of glass.|It hangs on a wall.
window|Home|Light comes through it.|It is made of glass.|You open it for fresh air.
roof|Home|It covers the top of a building.|Rain falls on it.|Tiles or tin may make it.
brush|Objects|It has bristles.|You use it on teeth or hair.|An artist dips it in paint.
spoon|Objects|A tool for eating.|It has a round bowl.|You stir soup with it.
knife|Objects|It has a sharp blade.|You cut food with it.|It sits beside a fork and spoon.
bag|Objects|You carry things in it.|Students bring one to school.|It may have a zip and straps.
crown|Objects|A royal headpiece.|Kings and queens wear it.|It is usually made of gold and jewels.
robot|Tech|A machine that follows commands.|Some look like people.|Factories use them to build things.
laptop|Tech|A portable computer.|It folds closed.|You type on its keyboard.
radio|Tech|It plays music and news.|Sound arrives through the air.|You tune it to a station.
train|Vehicles|It runs on tracks.|It carries many passengers.|It stops at stations.
plane|Vehicles|It flies in the sky.|It has wings.|You board it at an airport.
truck|Vehicles|A big vehicle.|It carries heavy loads.|A driver hauls goods on highways.
taxi|Vehicles|A car you can hire.|The driver takes you where you ask.|In New York it is often yellow.
bike|Vehicles|It has two wheels.|You pedal it.|Children first ride it with training wheels.
forest|Nature|A large area full of trees.|Many animals live there.|You can get lost in it.
river|Nature|Water flowing across land.|It ends at a sea or lake.|You cross it by a bridge.
lake|Nature|A body of water.|It is surrounded by land.|People go boating on it.
hill|Nature|A raised part of land.|It is smaller than a mountain.|Children roll down it.
storm|Weather|Dark clouds and rough weather.|Thunder and lightning may come with it.|People stay indoors during it.
ice|Weather|Frozen water.|It is cold and slippery.|It melts into liquid.
night|Time|The dark part of the day.|Stars come out.|You sleep during it.
music|Arts|Sounds arranged in a pleasant way.|You listen with headphones.|Singers and bands make it.
paint|Arts|Colored liquid.|Artists use it on canvas.|A wall gets a fresh coat of it.
dance|Arts|Moving to a rhythm.|Parties often have it.|Ballet is one kind.
piano|Arts|A musical instrument.|It has black and white keys.|You press the keys to play.
school|Places|Children go there to learn.|Teachers work here.|It has classrooms and a playground.
doctor|Jobs|A person who helps sick people.|They sometimes wear a white coat.|They use a stethoscope.
farmer|Jobs|A person who grows food.|They work on a farm.|They may drive a tractor.
chef|Jobs|A person in a restaurant kitchen.|They wear a tall white hat.|They cook meals.
pilot|Jobs|A person who flies.|They sit in a cockpit.|Passengers trust them to land safely.
soccer|Sports|A game with two teams.|Players mostly use their feet.|A goal is scored in a net.
tennis|Sports|A racket sport.|A net divides the court.|Wimbledon is a famous event.
chess|Games|A game of strategy.|It has kings and queens.|Pieces move on a board of black and white squares.
cards|Games|You hold them in your hand.|There are fifty-two in a deck.|Hearts and spades are suits.
""",
    "medium": """
galaxy|Space|A huge system of stars.|Ours is called the Milky Way.|It holds billions of suns bound by gravity.
comet|Space|A visitor from the outer solar system.|It has a glowing tail.|Halley's is the most famous one.
eclipse|Space|A rare sky event.|One heavenly body blocks light from another.|The moon can cover the sun during one.
glacier|Nature|A massive body of ice.|It moves very slowly.|It carves valleys over thousands of years.
canyon|Nature|A deep valley with steep sides.|A river often carves it.|The Grand one is in Arizona.
tornado|Weather|A violent spinning storm.|It forms a funnel shape.|It can lift houses off the ground.
kangaroo|Animals|It lives in Australia.|It carries its baby in a pouch.|It hops on strong back legs.
octopus|Animals|A soft-bodied sea creature.|It has eight arms.|It squirts ink to escape.
peacock|Animals|A bird known for its show.|The male has a colorful fan of feathers.|It spreads its tail to impress.
hedgehog|Animals|A small spiky mammal.|It rolls into a ball when scared.|It eats insects in gardens.
squirrel|Animals|A small rodent.|It has a bushy tail.|It stores nuts for winter.
cheetah|Animals|A big cat.|It is the fastest land animal.|It has black spots and runs short sprints.
noodles|Food|Long thin strands of dough.|They are boiled in water.|Popular in soup or stir-fry.
pancake|Food|A flat breakfast food.|It is cooked on a pan.|Syrup is poured on top.
popcorn|Food|A snack from corn kernels.|It pops when heated.|People eat it at the cinema.
yogurt|Food|A creamy fermented dairy food.|It can have fruit flavors.|Often eaten with a spoon from a cup.
pumpkin|Food|A large orange vegetable.|It is carved at Halloween.|Pie is made from it.
mushroom|Food|It grows in damp places.|It is a type of fungus.|It has a cap and a stem.
broccoli|Food|A green vegetable.|It looks like tiny trees.|Many children avoid it on their plate.
stadium|Places|A large venue for events.|Fans cheer from the stands.|Matches and concerts are held here.
harbor|Places|A sheltered part of the sea.|Boats dock there.|Fishing vessels return to it.
village|Places|A small community.|It is smaller than a town.|Farms and cottages surround it.
theater|Places|A place for performances.|Actors perform on a stage.|The audience sits in rows.
fountain|Places|Water shoots up from it.|It decorates parks and squares.|People toss coins into some.
keyboard|Tech|You type on it.|It has rows of keys.|It connects to a computer.
battery|Tech|It stores energy.|Remote controls need one.|It has positive and negative ends.
engineer|Jobs|A problem solver who builds things.|They design machines or bridges.|They often wear a hard hat on site.
firefighter|Jobs|A brave job.|They rush to emergencies.|They carry hoses and ride red trucks.
detective|Jobs|A person who solves mysteries.|They look for clues.|Sherlock Holmes was a famous one.
musician|Jobs|A person who makes melodies.|They play instruments or sing.|They perform on stage.
painter|Arts|An artist.|They work with colors and brushes.|Van Gogh was a famous one.
sculpture|Arts|A three-dimensional artwork.|Artists carve or mold it.|Michelangelo's David is a famous one.
basketball|Sports|A team sport.|Players dribble and shoot.|The ball goes through a hoop.
cricket|Sports|A bat and ball game.|It has wickets and overs.|Popular in India and England.
swimming|Sports|Moving through water.|There are lanes in a pool.|Strokes include freestyle and butterfly.
marathon|Sports|A very long race.|It covers just over forty kilometres.|Runners train for months.
skating|Sports|Gliding on a surface.|You wear special boots.|It can be done on ice or wheels.
holiday|Time|A time off from work or school.|People often travel.|Festivals and vacations count.
birthday|Time|A yearly celebration.|There is a cake with candles.|You get older on it.
calendar|Time|It shows days and months.|You hang it on a wall.|It helps you plan your year.
wizard|Fantasy|A magical person.|They carry a wand.|Gandalf is a famous one.
mermaid|Fantasy|A sea legend.|Half human, half fish.|Ariel is a famous one.
unicorn|Fantasy|A mythical horse.|It has a single horn.|It is a symbol of purity.
rabbit|Animals|A small furry pet.|It has long ears.|It hops and nibbles carrots.
tortoise|Animals|A slow reptile.|It carries a shell on its back.|It can live for over a hundred years.
lizard|Animals|A small reptile.|It has four legs and a long tail.|It can lose its tail to escape.
eagle|Animals|A powerful bird of prey.|It has sharp eyesight.|It is a national symbol of the United States.
donkey|Animals|A farm animal.|It has long ears.|It says hee-haw.
buffalo|Animals|A large grazing animal.|It has horns and a heavy body.|Herds once roamed the American plains.
walrus|Animals|A large Arctic animal.|It has long tusks.|It rests on ice floes.
raccoon|Animals|A masked night wanderer.|It has a ringed tail.|It washes its food with its paws.
hamster|Animals|A small pet.|It stuffs its cheeks with food.|It runs on a wheel.
otter|Animals|A playful river animal.|It floats on its back.|It holds hands with its mate while sleeping.
spider|Animals|It has eight legs.|It spins webs.|It catches flies.
turtle|Animals|A reptile with a shell.|It can swim in the sea.|It lays eggs on a beach.
lobster|Animals|A sea creature with claws.|It turns red when cooked.|It is a luxury seafood dish.
cabbage|Food|A leafy vegetable.|It is round and green.|Coleslaw is made from it.
tomato|Food|A red fruit often used as a vegetable.|It is used in ketchup.|It goes on pizza.
cucumber|Food|A long green vegetable.|It is crunchy and cool.|It is sliced into salads.
cheese|Food|A dairy food.|It is made from milk.|Mice are said to love it.
butter|Food|A creamy spread.|It is made by churning cream.|You put it on toast.
cereal|Food|A breakfast food.|It is poured into a bowl with milk.|It is made from grains.
muffin|Food|A small baked treat.|It is often baked in a cup.|Blueberry is a popular kind.
coconut|Food|A tropical fruit with a hard shell.|It holds sweet water inside.|It grows on palm trees.
peanut|Food|A snack in a shell.|Butter is made from it.|It grows underground.
tablet|Tech|A flat touchscreen device.|It is larger than a phone.|You swipe its screen to read books.
printer|Tech|It puts words on paper.|It uses ink.|You connect it to a computer.
speaker|Tech|It produces sound.|It plays music loudly.|It sits on a shelf or desk.
charger|Tech|It refills a device.|It has a cable and a plug.|You plug it into a wall outlet.
wallet|Objects|You keep money in it.|It fits in a pocket.|It holds cards and cash.
pencil|Objects|You write or draw with it.|It has a rubber at one end.|It needs sharpening.
scissors|Objects|A tool with two blades.|It cuts paper.|You hold it with fingers in loops.
ladder|Objects|You climb it.|It has rungs.|A painter uses it to reach high places.
bucket|Objects|A container with a handle.|You carry water in it.|Children fill it with sand at the beach.
candle|Objects|It gives a flickering light.|It is made of wax.|It sits on a birthday cake.
necklace|Objects|Jewelry worn around the neck.|It may have beads or a pendant.|It is fastened at the back with a clasp.
sweater|Clothing|A warm top.|It is knitted from wool.|You wear it in winter.
scarf|Clothing|It wraps around your neck.|It keeps you warm.|Knitted ones are popular in winter.
gloves|Clothing|They cover your hands.|They come in pairs.|You wear them in winter.
dress|Clothing|One piece of clothing.|Worn by women and girls.|It can be long or short.
subway|Vehicles|An underground railway.|It runs beneath a city.|You tap a card to enter.
ambulance|Vehicles|An emergency vehicle.|It has a loud siren.|It rushes patients to the hospital.
rickshaw|Vehicles|A small passenger vehicle.|It is common in Asian cities.|A driver pedals or powers it.
sailboat|Vehicles|It moves with the wind.|Canvas catches the breeze.|It glides on lakes and seas.
""",
    "hard": """
ephemeral|Language|Lasting a very short time.|Mayflies are said to be this.|The opposite of eternal.
serendipity|Language|A fortunate accident.|Finding something good by chance.|Penicillin's discovery is often called this.
nostalgia|Feelings|A sentimental longing.|Old songs may trigger it.|It looks fondly at the past.
resilience|Feelings|The ability to recover.|Bouncing back after hardship.|A rubber band shows a physical version of it.
solitude|Feelings|The state of being alone.|It can be peaceful.|A hermit chooses it.
curiosity|Feelings|A strong desire to know.|It famously harmed a cat.|It drives scientists to explore.
gratitude|Feelings|A warm thankful feeling.|You show it by saying thanks.|You feel it after receiving a kind gift.
archipelago|Geography|A group of islands.|Indonesia is a huge one.|Hawaii is another.
peninsula|Geography|Land almost surrounded by water.|Italy is shaped like one.|It connects to the mainland on one side.
plateau|Geography|A high flat area.|It is raised above the surrounding land.|Tibet has a famous one.
equator|Geography|An imaginary line.|It circles the middle of Earth.|It divides north from south.
horizon|Geography|Where the sky seems to meet land.|You see it at sunset.|You can never reach it.
atmosphere|Science|A layer of gases.|It surrounds a planet.|Earth's contains oxygen and nitrogen.
chemistry|Science|A school subject.|Elements and compounds are studied.|It involves experiments in a lab.
gravity|Science|An invisible force.|It keeps you on the ground.|Newton connected it with a falling apple.
evaporate|Science|To change from liquid to gas.|A puddle does this on a hot day.|Water becomes vapor.
algorithm|Tech|A set of steps.|Computers follow it to solve problems.|A recipe is a simple example.
database|Tech|An organized collection of information.|It is stored on computers.|You search it with queries.
password|Tech|A secret word.|It protects an account.|You should not share it.
internet|Tech|A global network.|It connects billions of devices.|You browse websites through it.
hologram|Tech|A three-dimensional image made of light.|Sci-fi movies show them floating in the air.|Credit cards carry a small shiny one.
satellite|Tech|An object orbiting a planet.|It helps with weather and GPS.|The moon is a natural one.
parliament|Society|A group of lawmakers.|They debate and pass laws.|The UK has a famous building for it.
economy|Society|The system of money and trade.|It includes jobs, prices and industry.|It can grow or shrink.
citizen|Society|A legal member of a country.|They have rights and duties.|A passport proves it.
heritage|Society|Things passed down.|Traditions and monuments belong to it.|UNESCO protects sites of world importance.
philosophy|Knowledge|The study of big questions.|Socrates and Plato practiced it.|It asks about existence and ethics.
mythology|Knowledge|A collection of ancient stories.|Gods and heroes feature in it.|Greek and Norse are famous kinds.
archaeology|Knowledge|The study of the past.|Scientists dig for artifacts.|Pyramids and ruins are its focus.
geography|Knowledge|A school subject.|You study maps and countries.|Rivers and mountains are its topics.
literature|Knowledge|Written works valued as art.|Novels and poems belong to it.|Shakespeare is a giant of it.
biography|Knowledge|A story of someone's life.|Written by another person.|You find it in a library's non-fiction.
cathedral|Places|A large church.|It has stained glass windows.|Notre-Dame is a famous one.
fortress|Places|A strongly defended building.|Armies once hid behind its walls.|It protects a city.
orchard|Places|Rows of fruit trees.|Apples grow here.|Pickers visit in autumn.
meadow|Nature|A grassy field.|Wildflowers grow there.|Cows may graze in it.
savanna|Nature|A grassy plain with scattered trees.|Lions roam this habitat.|The Serengeti is an example.
rainforest|Nature|A dense wet woodland.|It receives lots of rain.|The Amazon is the largest.
coral|Nature|It builds reefs.|Tiny animals form it.|The Great Barrier Reef is made of it.
mammal|Animals|A kind of animal.|It feeds its young milk.|Humans belong to this group.
predator|Animals|An animal that hunts.|A lion is one.|The prey tries to escape it.
migration|Animals|A seasonal journey.|Birds do it every year.|Wildebeest cross the Serengeti.
hibernate|Animals|To sleep through winter.|Bears do this.|Body functions slow down.
camouflage|Animals|A way to hide.|Chameleons are experts.|It helps animals blend in.
nocturnal|Animals|Active at night.|Owls and bats are this.|They sleep during the day.
platypus|Animals|A strange Australian mammal.|It has a duck-like bill.|It lays eggs.
flamingo|Animals|A pink wading bird.|It stands on one leg.|Its color comes from its diet.
seahorse|Animals|A tiny fish.|The male carries the babies.|Its head looks like a horse.
scorpion|Animals|An arachnid.|It has pincers and a stinger.|It lives in deserts.
espresso|Food|A strong coffee.|Italy made it famous.|It is served in a tiny cup.
croissant|Food|A flaky pastry.|It has a crescent shape.|It is a French breakfast.
spaghetti|Food|Long thin pasta.|You twirl it on a fork.|Often served with meatballs.
sushi|Food|A Japanese dish.|Rice and raw fish are common.|It is eaten with chopsticks.
avocado|Food|A green fruit.|It is used for guacamole.|It has a large pit.
cinnamon|Food|A warm spice.|It comes from tree bark.|It flavors rolls and apple pie.
vanilla|Food|A popular flavor.|It comes from orchid pods.|Ice cream is often this flavor.
lasagna|Food|An Italian dish.|It is layered pasta baked with sauce.|Cheese melts between the layers.
archery|Sports|A skill sport.|You use a bow.|Arrows aim for a target.
wrestling|Sports|A combat sport.|Opponents grapple on a mat.|Pinning is the goal.
badminton|Sports|A racket sport.|Players hit a shuttlecock.|A net splits the court.
opera|Arts|A dramatic musical performance.|Singers perform without microphones.|La Scala is a famous venue.
ballet|Arts|A graceful dance.|Dancers stand on their toes.|Swan Lake is a famous one.
poetry|Arts|Verses with rhythm.|Often uses rhyme.|A poet writes it.
""",
}
for _d, _block in HUSH_MORE.items():
    HUSH_RAW[_d] = HUSH_RAW[_d].rstrip() + "\n" + _block.strip() + "\n"

HUSH_ENTRIES = _parse(HUSH_RAW)
