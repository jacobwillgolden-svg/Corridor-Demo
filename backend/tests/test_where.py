"""Where the money goes, read from one line of the caller's and the question it answers."""

import pytest

from app import seed, where
from app.config import HELLO
from app.script import ASK_AMOUNT, ASK_CHANGE, ASK_NAME, ASK_WHERE, NO_DOMESTIC

ASKS_COUNTRY = "Which country are you sending the money to?"

INSIDE_THE_US = [  # What the caller says, what he had just asked, and whether they had asked to send something.
    ("Send $50 to Nick in Florida.", "", False),
    ("I want to send $50 to my dad in Florida.", "", False),
    ("Are you kidding me? $50 to Nick in Florida.", "", True),
    ("Well, I never said Nick is in India. He's in Florida.", "", True),
    ("Nick is in Florida, not India.", "", True),
    ("Not India, Florida.", "", True),
    ("Send 50 dollars to the United States.", "", False),
    ("Send $50 in the US.", "", False),
    ("Send $50 in Texas.", "", False),
    ("send 50 to the us", "", False),
    ("send 50 bucks to my friend in america", "", False),
    ("Send it to someone in the U.S. please.", "", True),
    ("I want to send money to my mom in Miami, Florida", "", False),
    ("send 50 to my brother in miami florida", "", False),
    ("Send $50 to my aunt in St. Louis, Missouri.", "", False),
    ("Send $50 to Nick in Panama City, Florida.", "", False),
    ("Send 100 to my mom in Atlanta, Georgia", "", False),
    ("Send $50 to Nick in Florida please, and make it quick", "", False),
    ("To my dad in Florida, fifty dollars.", "", False),
    ("Not USDT! $50 to Nick in Florida.", "", True),
    ("I'm in Texas and my mom is in Florida, send her 50 dollars.", "", False),
    ("Can I send money to Texas?", "", False),
    ("Can you send $50 to someone in the US?", "", False),
    ("Do you send to California?", "", False),
    ("Florida.", ASKS_COUNTRY, True),
    ("Texas", ASK_WHERE, True),
    ("To Texas, please.", ASK_WHERE, True),
    ("Virginia.", ASK_WHERE, True),
    ("New York City", ASK_WHERE, True),
    ("Washington, D.C.", ASK_WHERE, True),
    ("the States", ASK_WHERE, True),
    ("Atlanta, Georgia", ASK_WHERE, True),
    ("It's going to California.", ASK_WHERE, True),
    ("I said Florida.", ASK_WHERE, True),
    ("I just told you, Florida!", ASK_WHERE, True),
    ("My sister in Virginia", ASK_NAME, True),
    ("Nick in Texas", ASK_NAME, True),
    ("He lives in Ohio.", "", True),
    ("She's in New York and she needs it today.", "", True),
    ("Florida", ASK_CHANGE, True),
    ("Send it to Panama. No wait, Florida.", "", True),
    ("Send 100 dollars to Paris, Texas", "", False),
    ("send 100 to paris texas", "", False),
    ("Paris, Texas.", ASK_WHERE, True),
    ("Send 100 dollars to Melbourne, Florida", "", False),
    ("Send 50 to America.", "", False),
]

NOT_INSIDE_THE_US = [
    ("Virginia Lopez", ASK_NAME, True),
    ("Virginia", ASK_NAME, True),
    ("virginia lopez", ASK_NAME, True),
    ("Washington Silva.", "And what's the recipient's name?", True),
    ("Virginia Lopez.", "", True),
    ("Send 100 dollars to Virginia Lopez.", "", False),
    ("send 100 to virginia lopez", "", False),
    ("Send 100 to Virginia Lopez in Panama", "", False),
    ("It's for Washington Silva in Brazil.", "", True),
    ("Send 20 to Montana Jones in Canada", "", False),
    ("Send 50 to Joe Montana", "", False),
    ("Send 100 dollars to America Ferrera", "", False),
    ("Send 100 dollars to Maine Mendoza in the Philippines", "", False),
    ("Send 50 to Maria Washington in Colombia", "", False),
    ("I'm in Florida.", "", True),
    ("I'm over here in Florida.", "", True),
    ("Hi, this is Sarah, I'm in New York.", HELLO, False),
    ("Sarah in New York.", HELLO, False),
    ("This is Sarah from New York.", HELLO, False),
    ("This is Sarah in New York.", HELLO, False),
    ("I'm calling from Texas.", HELLO, False),
    ("New York.", "Where are you calling from?", True),
    ("A friend in New York told me about you.", HELLO, False),
    ("My friend in New York told me your fees are low.", "", True),
    ("I live in California and I want to send $100 to Colombia.", "", False),
    ("I want to send 100 dollars to my dad in Colombia. I'm in Florida.", "", False),
    ("I'm in Texas. Send $100 to Colombia.", "", False),
    ("Send it to my sister in Colombia from my account in New York.", "", True),
    ("Send 100 from Texas to Colombia", "", False),
    ("How long does it take from the US to Colombia?", "", False),
    ("My bank is in New York.", "", True),
    ("My money is in New York.", "", True),
    ("I moved to Texas last year.", "", True),
    ("Are you in the US?", "", True),
    ("Is this company based in the United States?", "", True),
    ("Do you have an office in New York?", "", True),
    ("Do I pay taxes on this in the US?", "", True),
    ("Can they pick it up in New York?", "", True),
    ("Send 50 US dollars to Nick in Panama.", "", False),
    ("50 US dollars", ASK_AMOUNT, True),
    ("50 U.S. dollars.", ASK_AMOUNT, True),
    ("100 in US currency", ASK_AMOUNT, True),
    ("Not in Florida. He's in Panama.", "", True),
    ("He's not in Florida, he's in Panama.", "", True),
    ("Florida? No, Panama.", "", True),
    ("Is crypto allowed in the USA?", "", False),
    ("Send 50 USDT to Nick in Florida.", "", False),
    ("Somewhere in South America.", ASK_WHERE, True),
    ("Send 100 to Mexico", "", False),
    ("Send it to us.", "", True),
    ("Yes.", NO_DOMESTIC, True),
    ("She used to live in New York.", "", True),
    ("She was in Texas last week.", "", True),
    ("I met him in California.", "", True),
    ("He's flying to New York tomorrow.", "", True),
    ("Joe Montana", ASK_WHERE, True),
    ("Latin America", ASK_WHERE, True),
    ("", "", False),
]

COUNTRIES = [  # The country he may quote.
    ("Send 100 to Colombia", "", "Colombia"),
    ("It's Columbia.", ASK_WHERE, "Colombia"),
    ("send 50 to indea", "", "India"),
    ("Send 50 to my sister in Medellín.", "", "Colombia"),
    ("London", ASK_WHERE, "United Kingdom"),
    ("To my sister in London.", ASK_NAME, "United Kingdom"),
    ("Send 100 to Paris.", "", "France"),
    ("She lives in Tel Aviv.", ASK_WHERE, "Israel"),
    ("He's in Edinburgh, Scotland.", "", "United Kingdom"),
    ("Korea", ASK_WHERE, "South Korea"),
    ("My son in British Columbia.", ASK_WHERE, "Canada"),
    ("Is it Panama? Yes, Panama.", "", "Panama"),
    ("Not India, Panama.", "", "Panama"),
    ("I said Panama, not India.", "", "Panama"),
    ("India? No, sorry, Panama.", "", "Panama"),
    ("Why India? I said Panama.", "", "Panama"),
    ("Send it to Panama. No wait, Colombia.", "", "Colombia"),
    ("Scratch that, send it to Colombia.", "", "Colombia"),
    ("Send 100 to Georgia in Israel", "", "Israel"),
    ("Georgia", ASK_WHERE, "Georgia"),
    ("I want to send $50 to my dad in Georgia.", "", "Georgia"),
    ("Send money to India from Canada.", "", "India"),
    ("I'm in Canada. Send 50 dollars to India.", "", "India"),
    ("Send 100 to Maria in Panama and 200 to Juan in Colombia.", "", "Panama"),
    ("Yes.", "Is it going to Panama?", "Panama"),
    ("Yes, that's right.", "You're sending it to Panama, right?", "Panama"),
    ("Panama, no more than 50 dollars.", ASK_WHERE, "Panama"),
    ("Why is the fee to India so high?", "", "India"),
    ("I don't know his last name but send 50 to India.", "", "India"),
    ("I don't have my ID, send 50 to India.", "", "India"),
    ("London, I think.", ASK_WHERE, "United Kingdom"),
    ("Send 100 to London, Ontario", "", "Canada"),
    ("Send 100 dollars to Mumbai India to Priya Shah", "", "India"),
    ("Send 100 to Paris France", "", "France"),
    ("Send 100 to Isreal for David Cohen", "", "Israel"),
    ("I was trying to send it to Colombia.", "", "Colombia"),
    ("She used to live in Colombia, but send it to Panama.", "", "Panama"),
]

NO_COUNTRY = [
    ("I want to send $50 to my dad.", ""),
    ("Send $50 to Nick in Indiana.", ""),
    ("I'm Indian.", ""),
    ("My Indian friend.", ASK_NAME),
    ("Send 50 to Niger.", ""),
    ("Send 50 to North Korea.", ""),
    ("Georgia", ASK_NAME),
    ("Georgia Lee", ASK_NAME),
    ("Paris Hilton", ASK_NAME),
    ("Juan Paris", ASK_NAME),
    ("Send 50 to Paris Hilton.", ""),
    ("Sydney", ASK_NAME),
    ("I'm in London.", ""),
    ("I'm calling from India.", HELLO),
    ("I live in India.", HELLO),
    ("Not India!", ""),
    ("I never said India.", ""),
    ("India? I never said India.", ""),
    ("Why India?", ""),
    ("Who said India?", ""),
    ("He isn't in India.", ""),
    ("I don't know anyone in India.", ""),
    ("Forget India.", ""),
    ("Anywhere but Panama.", ""),
    ("Panama or maybe Colombia.", ASK_WHERE),
    ("Send it to Panama. Scratch that.", ""),
    ("No.", "Is it going to Panama?"),
    ("Yes.", "Is it Panama or Colombia?"),
    ("London or Paris.", ASK_WHERE),
    ("Not Panama or Colombia.", ""),
    ("She used to live in Colombia.", ""),
    ("She was born in India.", ""),
    ("Send 50 to Ismael.", ""),
    ("Send 50 to Colombo.", ""),
    ("Yes.", ASK_WHERE),
]


@pytest.mark.parametrize("said, line, sending", INSIDE_THE_US)
def test_inside_the_us(said, line, sending):
    heard = where.read(said, line, sending)
    assert heard.domestic
    assert not heard.country


@pytest.mark.parametrize("said, line, sending", NOT_INSIDE_THE_US)
def test_not_inside_the_us(said, line, sending):
    assert not where.read(said, line, sending).domestic


@pytest.mark.parametrize("said, line, country", COUNTRIES)
def test_the_country_they_mean(said, line, country):
    heard = where.read(said, line, True)
    assert heard.country == country
    assert not heard.domestic


@pytest.mark.parametrize("said, line", NO_COUNTRY)
def test_no_country_is_made_of_it(said, line):
    assert where.read(said, line, True).country == ""


@pytest.mark.parametrize("name", seed.DESTINATIONS)
def test_every_country_we_send_to(name):
    for said in (name, name.lower(), f"To {name}.", f"send 50 to my dad in {name.lower()}", f"It's {name}, please."):
        heard = where.read(said, ASK_WHERE, True)
        assert (heard.country, heard.domestic) == (name, False), said
        assert where.read(f"Not {name}.", "", True).denied == {name}


def test_a_question_about_two_countries_is_no_doubt():
    """"Is Panama or Colombia cheaper?" asks for both quotes. "Panama or maybe Colombia" has to be settled first."""
    assert set(where.read("Is it cheaper to send 100 to Panama or Colombia?").given) == {"Panama", "Colombia"}
    settled = where.read("Panama or maybe Colombia.")
    assert settled.unsure and settled.given == ("Panama", "Colombia")
    assert where.read("London or Paris", ASK_WHERE).given == ("United Kingdom", "France")


def test_starting_over_forgets_what_came_before():
    assert where.read("Let's start over.").afresh
    again = where.read("Scratch that. 50 dollars to Juan in Colombia.")
    assert again.afresh and again.country == "Colombia"
    assert not where.read("That's wrong, make it 80.").afresh


@pytest.mark.parametrize("country, said", [
    ("Israel", "send 50 to isreal"), ("Philippines", "to the Phillipines"), ("Vietnam", "Veitnam"), ("Singapore", "in singapoor"),
    ("United Kingdom", "the untied kingdom"), ("Switzerland", "to switserland"), ("Germany", "in Germnay"), ("Ukraine", "ukrain"),
    ("Pakistan", "to pakastan"), ("Argentina", "in argentinia"), ("South Africa", "to south afrika"),
])
def test_misspelled_or_misheard(country, said):
    assert where.sounds_like(country, said)


@pytest.mark.parametrize("country, said", [
    ("India", "Send $50 to Nick in Indiana."), ("India", "I'm Indian"), ("India", "Indira Patel"), ("Nigeria", "to Niger"),
    ("Germany", "my german friend"), ("Australia", "to Austria"), ("Colombia", "my Colombian supplier"), ("France", "to Frances Lopez"),
    ("Georgia", "to Georgina"), ("South Korea", "a south korean friend"), ("Israel", "not isreal"), ("India", "to my dad"),
    ("United Kingdom", "the United States"), ("Canada", ""),
])
def test_another_word_is_not_a_misspelling(country, said):
    assert not where.sounds_like(country, said)


def test_the_place_is_out_of_the_way_of_a_name():
    """The script looks for a name in what's left. "London" isn't one here, and "Juan Paris" is."""
    assert "London" not in where.read("Send 100 to London", "", True).rest
    assert "Florida" not in where.read("Send $50 to Nick in Florida", "", True).rest
    assert "Nick" in where.read("Send $50 to Nick in Florida", "", True).rest
    assert "Juan Paris" in where.read("Juan Paris", ASK_NAME, True).rest
    assert "Virginia Lopez" in where.read("Send 100 to Virginia Lopez", "", True).rest
    assert "Mumbai" not in where.read("Send 100 to Mumbai India to Priya Shah", "", True).rest


READ_BACK = "Please confirm: send $50 to Maria Gonzalez in Panama, the fee is $0.80, and they receive 50 balboas. Shall I send it?"
QUOTED = "To send 50 dollars to Georgia, the fee is $2.40."


@pytest.mark.parametrize("said, line, heard", [  # The country, US for inside the United States, -Panama for "not Panama".
    ("send 50 dollars from the US to India", "", "India"),
    ("change the country from Panama to Colombia", READ_BACK, "Colombia"),
    ("from my US account to India", ASK_WHERE, "India"),
    ("She moved from Panama to Colombia", READ_BACK, "Colombia"),
    ("Send 50 dollars to Maria in Columbia, South Carolina", "", "US"),
    ("Columbia, South Carolina", ASK_WHERE, "US"),
    ("the state of Georgia", ASK_WHERE, "US -Georgia"),
    ("Georgia, USA", ASK_WHERE, "US"),
    ("I mean the state, not the country", QUOTED, "US -Georgia"),
    ("Atlanta", QUOTED, "US"),
    ("Panama City Florida", ASK_WHERE, "US"),
    ("to Maria in Panama City Florida, 50 dollars", "", "US"),
    ("Athens, Georgia", ASK_WHERE, "US"),
    ("Send 50 to my mom in Marietta, Georgia", "", "US"),
    ("Georgia", ASK_WHERE, "Georgia"),
    ("Panama City", ASK_WHERE, "Panama"),
    ("Miami", ASK_WHERE, "US"),
    ("Houston Texas", ASK_WHERE, "US"),
    ("Send 50 dollars to Dallas Texas", "", "US"),
    ("Las Vegas", ASK_WHERE, "US"),
    ("Send 50 dollars to Dallas Smith in Panama", "", "Panama"),
    ("Dallas Smith", ASK_NAME, ""),
    ("My dad is in Florida and he asked me to send it", READ_BACK, ""),
    ("My wife and I are in Texas", READ_BACK, ""),
    ("She doesn't live in the US", READ_BACK, ""),
    ("The money is in the US", READ_BACK, ""),
    ("To my mom in Panama, not my dad in Texas", "", "Panama"),
    ("She doesn't live in Panama anymore", READ_BACK, "-Panama"),
    ("She left Panama", READ_BACK, "-Panama"),
    ("It shouldn't be Panama", READ_BACK, "-Panama"),
    ("She's not in Panama", READ_BACK, "-Panama"),
    ("Scratch that, make it 20", READ_BACK, ""),
    ("Scratch that, make it Colombia", READ_BACK, "Colombia"),
    ("Send 50 dollars to Maria in Panama, scratch that, 80 dollars", "", "Panama"),
    ("Do I have to start over?", READ_BACK, ""),
    ("No, don't start over, just make it 80", READ_BACK, ""),
    ("Can we start over?", READ_BACK, "fresh"),
    ("Start over", READ_BACK, "fresh"),
    ("Scratch that", READ_BACK, "fresh"),
    ("forget that", READ_BACK, "fresh"),
    ("Scratch that, 40 dollars to Juan Perez in Colombia", READ_BACK, "Colombia fresh"),
    ("Scratch that. 50 dollars to Juan", READ_BACK, "fresh"),
    ("Forget that, send it to Colombia", READ_BACK, "Colombia"),
    ("Don't forget that she's in Panama", READ_BACK, "Panama"),
    ("I need to start over", READ_BACK, "fresh"),
    ("Why don't we start over", READ_BACK, "fresh"),
    ("Send 500 to my account in India", "", "India"),
    ("I've never sent money to India before", READ_BACK, "India"),
    ("I have employees in Colombia. Send them 50 dollars", "", "Colombia"),
    ("I have a client in India", "", "India"),
    ("my office in India", ASK_WHERE, "India"),
    ("It's for my house in India", "", "India"),
    ("I have a bank account in New York", READ_BACK, ""),
    ("My bank is in India", READ_BACK, ""),
    ("she's visiting Colombia", ASK_WHERE, "Colombia"),
    ("she went back to Colombia", ASK_WHERE, "Colombia"),
    ("he's on vacation in Colombia", ASK_WHERE, "Colombia"),
    ("she's traveling in Colombia", ASK_WHERE, "Colombia"),
    ("She was in Colombia, now she's in Panama", ASK_WHERE, "Panama"),
    ("I'm visiting Colombia", READ_BACK, ""),
    ("I'm flying to Colombia tomorrow", READ_BACK, ""),
    ("I moved to Texas", READ_BACK, ""),
    ("I'm going to send it to India", "", "India"),
    ("Panama, no?", ASK_WHERE, "Panama"),
    ("50 dollars to Maria in Panama, no, to Juan Perez", "", "Panama"),
    ("Panama? No.", READ_BACK, "-Panama"),
    ("Panama, no.", READ_BACK, "-Panama"),
    ("Panama, no, Colombia", ASK_WHERE, "Colombia"),
    ("she's from Colombia but lives in Panama", ASK_WHERE, "Panama"),
    ("she lives in Panama but she's from Colombia", ASK_WHERE, "Panama"),
    ("Send 50 to my friend from India", "", "India"),
    ("I'm calling from India", "", ""),
    ("I didn't say Panama I said Colombia", READ_BACK, "Colombia -Panama"),
    ("Sarah Wales", ASK_NAME, "person"),
    ("David Israel", ASK_NAME, "person"),
    ("israel lopez", ASK_NAME, "person"),
    ("georgia brown", ASK_NAME, "person"),
    ("John England", ASK_NAME, "person"),
    ("Wales", ASK_WHERE, "United Kingdom"),
    ("to India", ASK_NAME, "India"),
    ("Maria Panama", ASK_NAME, "Panama"),
    ("she moved to Berlin last year", ASK_WHERE, "Germany"),
    ("the first one", "Panama or Colombia?", "Panama"),
    ("The second one, please", "Panama or Colombia?", "Colombia"),
    ("Hi, this is Georgia", "Who's calling?", ""),
    ("I'm in Florida", ASK_WHERE, ""),
    ("She used to live in New York", READ_BACK, ""),
    ("Well, I never said Nick is in India. He's in Florida.", READ_BACK, "US -India"),
    ("To Panama. No wait, Florida", "", "US"),
    ("Not Panama or Colombia", READ_BACK, "-Colombia -Panama"),
    ("I never said Panama!", READ_BACK, "-Panama"),
])
def test_all_that_a_line_says(said, line, heard):
    found = where.read(said, line, line != "Who's calling?")
    parts = [*found.given, *(["US"] if found.domestic else []), *(f"-{country}" for country in sorted(found.denied))]
    assert " ".join([*parts, *(["fresh"] if found.afresh else []), *(["person"] if found.person else [])]) == heard
