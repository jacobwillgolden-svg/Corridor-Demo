from __future__ import annotations

import math
import re
from dataclasses import dataclass, field, replace
from difflib import SequenceMatcher
from decimal import Decimal
from typing import Any

from app.adapters.crm import CRMAdapter
from app.adapters.payments import PaymentsAdapter
from app import coins, countries, funding, hearing, routes, slips, where
from app.clock import Clock, SystemClock
from app.config import GOODBYE, QUOTE_TTL_SECONDS
from app.seed import COINS, LEAST_COIN_USD, SPOKEN_CURRENCY, UNSUPPORTED
from app.where import AGREES
import unicodedata

from app.numbers import MAX_USD, extract_money, extract_numbers, parse_money, scan_money

_FILLERS = {
    "uh",
    "um",
    "please",
    "thanks",
    "thank",
    "you",
    "the",
    "a",
    "an",
    "to",
    "for",
    "of",
    "and",
    "in",
    "it",
    "okay",
    "ok",
    "now",
    "im",
    "i'm",
    "am",
    "money",
    "transfer",
    "sir",
    "maam",
}
# These say yes only beside one of _YES_WORDS: "confirm the fee" and "sounds good" aren't a yes.
_YES_WORDS = {"yes", "yeah", "yep", "yup", "sure", "absolutely", "definitely"}
_BESIDE_YES = {"that", "thats", "fine", "this", "all", "with", "fee", "just", "its", "is", "lets", "good", "perfect", "great", "cool", "indeed", "oh", "already", "si", "haan", "go", "then", "alright"}
_UNFINISHED = {"and", "to", "for", "of", "in", "with", "a", "an", "the", "just", "or", "is", "its", "lets"}  # "Yes, and..."
_AMOUNT_WORD = re.compile(r"\b(?:grand|half|max|maximum|limit|couple|few|dozen|same|all|everything|rest|as much)\b|\b(?:quarters?|thirds?|fifth|tenth|percent|every (?:last )?bit|whole lot) of (?:my|the)\b", re.IGNORECASE)
_COUNTRY = countries.PAYOUT
_PLACE = rf"(?i:{countries.PAYOUT_PATTERN})"
_OBJECTS = re.compile(
    r"\b(?:change something|changed my mind|start(?:ing)? (?:over|again)|scratch that|forget that|"
    r"not what i (?:said|asked(?: for)?|meant|wanted)|i (?:never|didn't|did not) (?:say|said|ask for|asked for) that|"
    r"(?:correct|fix|change|edit|amend|adjust) (?:it|that|this|them)(?! (?:to|for|into|from|is|was|with|by|up|down|back)\b)|"
    r"that(?:'s| is| was) (?:wrong|not right|incorrect|not correct)(?! away| now)|you (?:misheard|misunderstood|got (?:that|it|me) wrong)(?: me)?)\b",
    re.IGNORECASE,
)
_NOT_AN_OBJECTION = re.compile(  # "What if I changed my mind?", "I haven't changed my mind."
    r"\b(?:if|in case)\b[^.?!,]*$|n't $|\bnot $|\b(?:do|did|will|would|should|must) (?:i|we|you) (?:\w+ )?(?:to )?$|"
    r"\b(?:don't|do not|didn't|won't|never|no need|not) (?:(?:want|need|have|going) )?(?:to )?$", re.IGNORECASE
)
_LATER_ON = re.compile(r"\b(?:can|could|may|do) (?:i|we|you)\b[^.?!]*\b(?:later|after|afterwards?|once)\b", re.IGNORECASE)
_SAYS_MORE = re.compile(  # What to change, or something else they want: "That's not what I said. Let me talk to a person."
    r"\b(?:names?|amount|country|fees?|network|person|recipient|bank|balance|spel\w+|price|rate|address|cancel\w*|never ?mind|human|manager|"
    r"agent|supervisor|someone|somebody|bye|goodbye|hang up|help|again|repeat|(?:don't|do not) (?:send|do))\b|\b(?:what|why|how|who|where|when|which)\b[^.?!]*\?|"
    r"(?-i:\b(?:to|for|it's|is|meant|said|mean)\s+[A-Z][a-z]+|\b[A-Z][a-z]+ [A-Z][a-z]+)",
    re.IGNORECASE,
)
_THE_SAME = re.compile(  # Once one is sent: "the same again", "send her another fifty".
    r"\b(?:same|again|another|as before|like before|last time|there|one more|once more|more)\b|\b(?:send|give|pay|wire)\s+(?:her|him|them)\b", re.IGNORECASE
)
_SAME_PLACE = re.compile(r"\bsame\b(?! (?:amount|name|person|fee)\b)", re.IGNORECASE)  # "The same for Juan Perez" goes there too.
_ONLY_ASKS = re.compile(r"\?|^\W*(?:how|when|where|what|which|why|who|did|has|have|is|was|will|does|do (?:you|i|we|they))\b", re.IGNORECASE)
_CALLED_OFF = re.compile(
    r"(?<!n't )(?<!not )\b(?:cancel (?:it|that|this|everything|the (?:transfer|payment|send|swap|whole thing))|never ?mind)\b", re.IGNORECASE
)
_ONLY_CANCELS = re.compile(  # When it's all they say.
    r"\W*(?:(?:no|please|ok|okay|actually|just|sorry|wait)\W+)*(?:cancel|(?:don't|do not) (?:send|do|swap|sell|buy) (?:it|that|anything)|forget (?:about )?(?:it|that))"
    r"(?:\W+(?:please|thanks))*\W*", re.IGNORECASE
)
CHANGED = "the caller changed the request; ask for a new quote"
WHO_FIRST = "the caller isn't verified yet; ask for their customer ID and phone digits first. What they asked for is kept"
_NOT_THIS = re.compile(
    r"\b(?i:not|instead of|rather than) (?:[A-Z][a-z][\w'-]* [A-Z][a-z][\w'-]*|"
    r"(?i:(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|\w+teen|\w+ty|hundred|thousand|and)\b[ -]?){2,}|[\w$.,]+)"
)
_CAN_YOU = re.compile(r"\b(?:can|could|would|will) (?:you|it|we|i) (?:please )?(?:make|send|change|switch|do|go)\b", re.IGNORECASE)  # Asks for it, "?" or not.
_SOMEONE_INSTEAD = re.compile(
    r"\b(?:to|for) (?!my\b|the\b|her\b|him\b|them\b|me\b|your\b|that\b|this\b|it\b|a\b)[^\W\d]+(?: [^\W\d]+)? instead\b"
    r"|\brecipient (?:should be|is) (?!right|correct|fine|good|ok)[^\W\d]+|\b(?-i:[A-Z][a-z]+) should get (?:it|this|that)\b",
    re.IGNORECASE,
)
_TO_SOMEONE = re.compile(
    rf"\b(?:to|for|it's|name is|name's) (?!{_PLACE}|January|February|March|April|May|June|July|August|September|October|November|December)"
    r"[A-Z][a-z][\w'-]* [A-Z][a-z][\w'-]*"
    rf"|\b(?:(?i:make it|it's|send it) (?i:for|to)|(?i:for|to) (?i:her|his|my|their) [a-z]+) (?!{_PLACE})[A-Z][a-z][\w'-]*"
)
_SMALL_NAME = re.compile(rf"\b(?:send|make|give) it (?:to|for) (?!my |the |her |his |their |a |{_PLACE}|me|him)([a-z]{{3,}} [a-z]{{3,}})\W*$")
_MY_NAME = re.compile(r"\b(?:my name(?:'s| is)|i'm|i am|this is) [\w' -]+", re.IGNORECASE)
_ASKS_CHANGE = re.compile(  # "She pays 900 a month" and "we're from Nigeria" ask for nothing.
    r"\b(?:make|change|switch|instead|lower|raise|less|more|not|no|don't|actually|sorry|wrong|should|meant|mean|rather|use|only|just|send|say|"
    r"increase|up|down|reduce|cut|name|goes|go|to|wait)\b|\bit'?s (?!her |his |my |the |a )", re.IGNORECASE
)
NEW_AMOUNT = re.compile(  # "Make it 252.33." Without one of these it is the total he has told them: "So 252.33 altogether."
    r"\b(?:make|change|switch|instead|lower|raise|less|more|not|no|don't|actually|wrong|should|said|meant|rather|only|just|let's|let me|first|try|start|take|want|like|needs?|"
    r"(?:how|what) about|round|amount)\b|\bsend (?:(?:her|him|them) )?\$?\d|(?<!\bfee )\bit's \$?\d", re.IGNORECASE
)
_MAKES_IT = re.compile(r"\b(?:make|change|switch|instead|send|should|actually|rather|needs?)\b|^\W*no\b(?! problem)", re.IGNORECASE)  # "It's only 83.40 rupees" is the rate, "Make it 83.40 rupees" isn't.
THEY_GET = re.compile(r"\b(?:she|he|they) (?:should |must |will |has to |have to |needs? to )?(?:gets?|receives?|end up with)\b", re.IGNORECASE)
_SAYS_BACK = re.compile(  # "So 248 then", to the $248.75 he has read out. "Make it 248" is another amount.
    r"\W*(?:(?:so|yes|yeah|ok|okay|right|good|great|i see|that's|i get|about|dollars|bucks|and change|then|altogether|in total|\d[\d,]*(?:\.\d+)?)\b\W*)+", re.IGNORECASE
)
AND_ANOTHER = re.compile(  # "And 100 to Tom Baker", once one was read back: that is a second one, and it doesn't change the first.
    rf"^\W*(?:and|then)\b(?!.*\b(?:make|change|instead|actually|rather|not)\b)[^.?!]*\d[^.?!]*\bto\s+(?!it\b|that\b|this\b|the\b|{countries.PAYOUT_PATTERN})[a-z]", re.IGNORECASE
)
_ALSO_ONE_MORE = re.compile(  # "I also need to send something to India", "later I want to send to Juan": another one, in the same way.
    r"^(?!.*\b(?:make|change|instead|actually|rather|not|no|wait|sorry|only|it|this|that|name)\b).*\b(?:also|another(?! (?:person|amount|country|recipient)\b)|later|next)\b.*\b(?:send|transfer|wire|pay)\b", re.IGNORECASE
)
_SAYS_SEND = re.compile(r"\b(?:send it|go ahead|do it)\b")  # "Looks good, send it."
_ASKS_FOR_IT_AGAIN = re.compile(r"\bplease confirm\b|\bsend (?:(?:some|more|a|another|new) )?(?:money|cash|dollars?|funds|transfer|payment)\b")  # A request, or his own words back.
_FULL_NAME = re.compile(r"\b(?:to|for|it's|is|name's) ([A-Z][a-z][\w'-]*) ([A-Z][a-z][\w'-]*)")
_MILD = (
    "sounds good to me",
    "looks good to me",
    "that works",
    "works for me",
    "works",
    "right",
    "sounds good",
    "sounds right",
    "looks good",
    "looks right",
    "looks correct",
    "all right",
    "go on",
    "final answer",
)
_AFFIRM = (
    "that is fine",
    "thats fine",
    "go for it",
    "of course",
    "sure thing",
    "lets do it",
    "lets go",
    "im happy with that",
    "i am happy with that",
    "that is correct",
    "that's correct",
    "thats correct",
    "that is right",
    "that's right",
    "thats right",
    "i confirm",
    "go ahead",
    "send it",
    "do it",
    "no problem",
    "yes",
    "absolutely",
    "yeah",
    "yep",
    "yup",
    "sure",
    "correct",
    "confirm",
    "confirmed",
    "proceed",
    "agreed",
    "i agree",
    "definitely",
    "affirmative",
    "you bet",
    "please do",
    "i said yes",
    "i do",
    "send",
)
_THAT_IS_RIGHT = {phrase for phrase in _AFFIRM if re.search(r"\b(?:right|correct|fine)$", phrase)}  # "Panama, correct." says that of Panama.


@dataclass
class PolicyResult:
    allowed: bool
    reason: str
    data: dict[str, Any] = field(default_factory=dict)
    stage: str = "greeting"

    def as_tool_payload(self) -> dict[str, Any]:
        payload = {
            "allowed": self.allowed,
            "policy": "allowed" if self.allowed else "refused",
            "reason": self.reason,
            "stage": self.stage,
        }
        payload.update(self.data)
        return payload


@dataclass
class PreparedTransfer:
    transfer_id: str
    quote_id: str
    amount_usd: float
    send_currency: str
    receive_currency: str
    fee_usd: float
    recipient_name: str
    recipient_account_last4: str
    destination_name: str
    readback: str
    prepared_at_turn: int
    corridor_id: str
    kind: str = ""  # One of `coins.ACTIONS`. Empty: dollars to a person.
    coin: str = ""
    coin_amount: float = 0.0
    pay_from: str = ""  # Dollars: the balance, or the bank.
    give: tuple[str, float] | None = None  # One coin for another: the one that goes out.
    network: str = ""  # A coin that is sent: the network it was read back with.
    amount_since: int = 0  # Since when this amount was read back. It may have been for somebody else first.


# "What does it cost to send 500 to India?" asks for a price, and "send 500 to India" for more than that.
_FEES = r"(?<!school )(?<!tuition )(?<!university )(?<!college )(?<!hospital )(?<!visa )(?<!exam )(?<!legal )fees?"  # Those are what the money is for.
_ASKS_PRICE = re.compile(
    rf"\b(?:{_FEES}|costs?|charges?|(?<!interest )rates?|prices?|quotes?|commission|expensive|how (?:long|fast|soon|quick\w*))\b|"
    r"\bhow much (?:is|does|do|would|will|are|(?:she|he|they|it) (?:gets?|receives?))\b(?! i\b)|\b(?:what|how much) (?:do|would|will) (?:i|we) (?:have to |need to )?pay\b",
    re.IGNORECASE,
)
_ASKS_FOR_IT = re.compile(r"\b(?:send|transfer|wire|pay|give|move|swap|buy|sell|convert|exchange|trade)\w*\b", re.IGNORECASE)


def asks_what_it_costs(turns: list[str]) -> bool:
    """Who asks for a price hears it before the ID. "And to Colombia?" goes on asking, "then send it" doesn't."""
    for turn in reversed(turns):
        if _ASKS_PRICE.search(turn):
            return True
        if _ASKS_FOR_IT.search(turn):
            return False
    return False


def objection(text: str) -> str:
    """"That's wrong" stops what he was doing. "only": he asks what to change. "more": the line says so already, or asks for something."""
    text = (text or "").replace("\u2019", "'")
    found = _OBJECTS.search(text)
    if not found or _NOT_AN_OBJECTION.search(text[: found.start()]) or _LATER_ON.search(text):
        return ""
    rest = _OBJECTS.sub(" ", text)
    numbers = extract_numbers(re.sub(r"\b(?:no|that|this|the|another|right|wrong|which) one\b", " ", rest, flags=re.IGNORECASE))
    more = any(numbers) or coins.talk(rest) or countries.places(rest) or _TO_RELATIVE.search(rest) or _SAYS_MORE.search(rest)
    if not more:
        heard = where.read(rest, "", True)
        more = heard.given or heard.denied or heard.domestic
    return "more" if more else "only"


class PolicyEngine:
    """Code decides money movement. The model only talks and requests tools."""

    def __init__(
        self,
        crm: CRMAdapter,
        payments: PaymentsAdapter,
        clock: Clock | None = None,
        quote_ttl_seconds: int = QUOTE_TTL_SECONDS,
        tries: Any = None,
    ) -> None:
        self.crm = crm
        self.payments = payments
        self.clock = clock or SystemClock()
        self.quote_ttl_seconds = quote_ttl_seconds
        self.stage = "greeting"
        self.verified = False
        self.customer: dict[str, Any] | None = None
        self.caller_turns: list[str] = []
        self.current_quote: dict[str, Any] | None = None
        self.open_quotes: set[str] = set()  # The caller may compare quotes until they change course.
        self.places: list[where.Where] = []  # What each turn of the caller's says about where it goes.
        self.about = ""  # What they last asked to send: "dollars" or "coins".
        self.domestic = False  # This turn asks for dollars inside the United States.
        self.objection = ""  # This turn only says that it's wrong: "change", what was waiting, or "late", what is sent already.
        self.line = ""  # All he said the last time he spoke.
        self.prepared: PreparedTransfer | None = None
        self.dropped: PreparedTransfer | None = None  # The one before, so that a change asked for since isn't lost with it.
        self.last_sent = ("", "")  # The country and the person of the last dollars sent, for "the same again".
        self.confirmed_transfer: dict[str, Any] | None = None
        self.handed_off = False
        self._transfer_seq = 0
        self.whose_idea = ""  # Asked when it sounds like a scam: "asked", then "own" or "told".
        self.scam_asked_at = self.cleared_at = 0
        self.sent_at_turn = 0  # What was said before the last transfer was about that one.
        self.relatives: dict[str, str] = {}  # A reason to double-check, never evidence of a name.
        self.off_at = 0
        self.wanted: dict[str, Any] = {}  # The send a swap is for, so he can go back to it.
        self.network_heard_at = 0  # A network refused for the address isn't asked for again by a later "yes".
        self.network_kept = ("", "", "")  # Asked for before a swap, for the send the swap is for: the coin, who to, the network.
        self.warned: set[tuple[Any, ...]] = set()  # Slips he has already spoken up about.
        self.verify_failures = 0
        self.verify_locked = False
        self._last_wrong: tuple[int, str, str] | None = None
        self.tries = tries  # The same visitor's wrong tries in earlier calls.
        self.agent_speech = ""
        self.readback_spoken = False
        self.readback_played = False
        self.readback_played_at: int | None = None
        self.last_agent_at_caller = 0
        self.new_addresses: dict[tuple[str, str, str], str] = {}  # Made up for somebody who isn't saved, and kept once it's sent.
        self.asked: dict[int, str] = {}  # What he asked, by the caller's turn that answers it.
        self.known_since = 0  # The turn of whoever has the phone now. Digits said before it were somebody else's.
        self.verified_at = 0  # The turn after the one that showed it.
        self.passed_on = False  # This turn says that somebody else has the phone.
        self.said_goodbye = False  # He did. Who says hello after that may be anybody.
        self.asked_for: dict[str, Any] = {}  # A quote he wouldn't give before the ID, so that it isn't forgotten after it.

    def record_caller_turn(self, text: str) -> None:
        from app import who  # It reads spoken digits as this module does.

        line, since = self.line, self.caller_turns[self.sent_at_turn :]
        self.caller_turns.append(text)
        self.passed_on = bool(self.customer) and self._is_another(text, line)
        if self.passed_on or self.said_goodbye and who.starts_a_call(text):
            self._somebody_else()
            line, since = "", []
        self.said_goodbye = False
        waiting = bool(self.current_quote or self.prepared or self.open_quotes)
        asked_before = waiting or any(where.asks_to_send(turn) for turn in since)
        heard = where.read(text, line, asked_before)
        if not (heard.given or heard.denied or heard.domestic) and (place := self._the_same_place(text)):
            heard = replace(heard, given=(place,))
        self.places.append(heard)
        self._hear_what_is_sent(text, line, heard.country)
        self.domestic = heard.domestic and self.about != "coins"
        objects = objection(text)
        anew = waiting or any(where.asks_to_send(turn) and (_CAN_YOU.search(turn) or not _ONLY_ASKS.search(turn)) for turn in since)
        self.objection = "" if objects != "only" else "change" if waiting else "late" if self.confirmed_transfer and not anew else ""
        quote = self.current_quote or {}
        # Without a current one, any that is still open.
        going = {quote.get("destination_name")} if quote else {(self.payments.get_quote(one) or {}).get("destination_name") for one in self.open_quotes}
        off = (_CALLED_OFF.search(text) or _ONLY_CANCELS.fullmatch(text)) and not _LATER_ON.search(text) and "?" not in text
        if objects or off or heard.afresh or who.says_an_amount(text):
            self.asked_for = {}
        if off:
            self.off_at = len(self.caller_turns)  # What comes after it is another transfer.
        if waiting and (
            self.domestic or objects or off or going & heard.denied or self.about == "dollars" and quote.get("kind")
        ):
            self.discard_quotes()
            if heard.afresh:
                self.network_heard_at = len(self.caller_turns) - 1
        if heard.afresh and self.dropped:
            now = len(self.caller_turns) - 1
            self.dropped = replace(self.dropped, prepared_at_turn=now, amount_since=now)
        if self.readback_played:
            self.agent_speech = ""  # To tell a second read-back from the first.

    def _is_another(self, text: str, line: str) -> bool:
        from app import handover, who
        from app.callers_name import callers_name  # It reads names as the script does, and the script needs this module.

        assert self.customer is not None
        customer_id = str(self.customer["customer_id"])
        if who.another(text, _digits_of(customer_id), str(self.customer.get("phone_last4") or ""), line) == "claims":
            return True
        name, saved = callers_name(self.caller_turns[self.known_since : -1]), tuple(str(person["name"]) for person in self.crm.contacts(customer_id))
        fresh = not name and len(self.caller_turns) - 1 == self.verified_at
        return handover.takes_over(text, str(self.customer["full_name"]), name, line, fresh, saved)

    def _somebody_else(self) -> None:
        """Another customer, or somebody who has the phone now. Nothing said before this turn is theirs, and the account is closed."""
        self.discard_quotes()
        self._drop_transfer_state()
        self.verified, self.customer, self.stage = False, None, "verification"
        self.known_since = self.sent_at_turn = len(self.caller_turns) - 1
        self.about = ""
        self.said_goodbye = False
        self.relatives, self.new_addresses = {}, {}

    def _hear_what_is_sent(self, text: str, line: str, country: str) -> None:
        """Dollars or coins. On a live call on 2026-12-20 "$50 to my dad" became 50 USDT, because he had asked for USDT before."""
        text = hearing.without_remarks(text, bool(self.about))  # "I've got 1,500 USDC as well" asks for no USDC.
        swapping = (self.current_quote or {}).get("kind") in coins.SWAPS
        if coins.dollar_send(text, self.about == "coins", line, country, swapping):
            self.about = "dollars"
        elif coins.asked_for(text, line) and countries.question_place(text) is None:
            self.about = "coins"

    def _the_same_place(self, text: str) -> str:
        """The country of the last transfer, when they ask for the same again. Not for somebody else, not for "Is it there yet?",
        and never in the place of a country they gave since."""
        place, who = self.last_sent
        if not place or not _THE_SAME.search(text) or self.about == "coins" or coins.talk(text) or self.country_said():
            return ""
        if _ONLY_ASKS.search(text) and not _CAN_YOU.search(text):
            return ""
        if _SAME_PLACE.search(text):
            return place
        if not (re.search(r"\b(?:same|before|last time|again|once more)\b", text, re.IGNORECASE) or where.asks_to_send(text) or extract_numbers(text)):
            return ""
        for match in where.TO_WHOM.finditer(text):
            named = match[1].lower()
            if named not in who.lower().split() and self.relatives.get(named) != who and not extract_numbers(named):
                return ""
        return place

    def discard_quotes(self) -> None:
        """The caller took it back, so no quote from before can be prepared or sent. What they said still counts."""
        self.open_quotes.clear()
        self.current_quote = None
        self.wanted = {}
        self.network_kept = ("", "", "")
        self._drop_prepared()
        if self.stage in ("quoting", "readback", "awaiting_yes"):
            self.stage = "verified" if self.verified else "verification"

    def record_agent_speech(self, text: str) -> None:
        piece = " ".join((text or "").split())
        if not piece:
            return
        had_it = self._speech_covers_readback(self.agent_speech)
        self.agent_speech = f"{self.agent_speech} {piece}".strip()
        self.line = piece if self.last_agent_at_caller != len(self.caller_turns) else f"{self.line} {piece}".strip()
        self.last_agent_at_caller = len(self.caller_turns)
        self.said_goodbye = self.said_goodbye or GOODBYE in piece
        if "?" in piece:
            self.asked[len(self.caller_turns)] = piece
        # Not when he only says something after it, such as "I didn't catch that" to a noise.
        if self.prepared and not had_it and self._speech_covers_readback(self.agent_speech):
            self.readback_spoken = True
            self.readback_played = False

    def mark_readback_played(self, cut: bool = False) -> None:
        """He finished speaking, or was cut off. Only the read-back itself counts, not the lines he says after it."""
        if not self.prepared or self.readback_played:
            return
        if cut:
            self.agent_speech = ""
            self.readback_spoken = False
        elif self.readback_spoken and self._speech_covers_readback(self.agent_speech):  # Still the last words he said.
            self.readback_played = True
            self.readback_played_at = len(self.caller_turns)

    def verify_caller(self, customer_id: str, phone_last4: str) -> PolicyResult:
        customer_id = _full_id(customer_id)
        tried = (_as_text(customer_id) or "").strip().upper()[:40]
        if self.verify_locked or (self.tries and self.tries.locked(tried)):
            self._drop_transfer_state()
            self.verified = False
            self.customer = None
            self.stage = "handed_off"
            return PolicyResult(
                False,
                "verification locked after three failures; a person must continue",
                stage=self.stage,
            )
        customer_text = _as_text(customer_id)
        phone_text = _as_text(phone_last4)
        if customer_text is None or phone_text is None:
            return self._verify_failed(tried)
        if not _caller_said_identity(self.caller_turns[self.known_since :], customer_text, phone_text):
            if not self.verified:
                self.stage = "verification"
            return PolicyResult(
                False,
                "the caller has not said those digits; ask for them",
                stage=self.stage,
            )
        if self.customer and _digits_of(customer_text) != _digits_of(str(self.customer["customer_id"])):
            self._somebody_else()  # The model checks the next one itself. The account of the one before is closed first.
        customer = self.crm.verify_identity(customer_text.strip(), phone_text.strip())
        if not customer:
            again = (len(self.caller_turns), tried, phone_text.strip())
            if again == self._last_wrong:  # The model and then the script, on the same words of the caller's.
                return PolicyResult(False, "verification failed", stage=self.stage)
            self._last_wrong = again
            return self._verify_failed(tried)
        if self.tries:
            self.tries.tried(tried, True)
        self._drop_transfer_state()
        self.open_quotes.clear()  # A price from before the ID is looked up again, so that the limit comes first.
        self.verified = True
        self.verified_at = len(self.caller_turns)
        self.customer = customer
        self.stage = "verified"
        needs_person = customer["kyc_status"] != "complete" or bool(customer["sanctions_hold"])
        reason = "needs review by a person" if needs_person else "caller verified"
        asked, self.asked_for = self.asked_for, {}
        return PolicyResult(
            True,
            reason,
            data={
                "customer_id": customer["customer_id"],
                "full_name": customer["full_name"],
                "needs_person": needs_person,
                "bank_linked": bool(customer.get("bank")),
                **({} if needs_person else self._holds()),
                **({} if needs_person or not asked else self._what_they_asked_for(asked)),
            },
            stage=self.stage,
        )

    def _what_they_asked_for(self, asked: dict[str, Any]) -> dict[str, Any]:
        """The quote he wouldn't give before the ID, and whether it's too much, so it can be said at once."""
        worth, given = asked["worth"], {key: value for key, value in asked.items() if key != "worth"}
        over = self._over_the_limit(worth)
        return {"asked_for": given, **({"over_limit": True, **over} if over is not None else {})}

    def _holds(self) -> dict[str, Any]:
        """What the caller has, and whom coins can go to: for the caller alone, so only once they're verified."""
        assert self.customer is not None
        now = self.crm.get_customer(self.customer["customer_id"]) or self.customer
        if now.get("balances") is None:
            return {}
        saved = [{"name": person["name"], "coins": list(person["coins"])} for person in self.crm.contacts(now["customer_id"])]
        return {"balances": dict(now["balances"]), "contacts": saved}

    def get_quote(
        self,
        destination: str = "",
        amount_usd: float | None = None,
        kind: str = "",
        coin: str = "",
        coin_amount: float | None = None,
        from_coin: str = "",
        from_amount: float | None = None,
        pay_from: str = "",
    ) -> PolicyResult:
        if not (kind in (coins.BUY, coins.SWAP) and coins.which(coin)[:1] == [self.wanted.get("coin")]):
            self.wanted = {}
        if kind == coins.SEND:
            refused = self._coin_destination_gate(_as_text(destination) or "")
            if refused:
                return refused
        if kind in coins.ACTIONS or coin:
            return self._coin_quote(kind, coin, amount_usd, coin_amount, from_coin, from_amount)
        dest = _as_text(destination)
        if dest is None or not dest.strip():
            return PolicyResult(False, "destination is required", stage=self.stage)
        amount = parse_money(amount_usd)
        if amount is None and not _far_over(amount_usd):
            return PolicyResult(False, "amount must be a finite number with at most 2 decimals", stage=self.stage)
        corridor = self._corridor(dest)
        if not corridor:
            return PolicyResult(
                False,
                UNSUPPORTED,
                stage=self.stage,
            )
        worth = float(amount) if amount is not None else float("inf")
        refused = self._before_a_price(worth, {"destination": corridor["destination_name"], "amount_usd": amount_usd, **({"pay_from": pay_from} if pay_from else {})})
        if refused:
            return refused
        return self._quoted(self.payments.create_quote(
            corridor["id"], worth, self.quote_ttl_seconds, funding.BANK if pay_from == funding.BANK else funding.BALANCE
        ))

    def too_much(self, amount_usd: Any, kind: str = "") -> PolicyResult | None:
        """The amount alone, before he asks where it goes or in which coin: nobody should answer that for nothing."""
        amount = parse_money(amount_usd)
        if not self.verified or not self.customer or amount is None and not _far_over(amount_usd):
            return None
        return self._over_limit_already(float(amount) if amount is not None else float("inf"), kind)

    def _before_a_price(self, amount_usd: float, asked: dict[str, Any], kind: str = "") -> PolicyResult | None:
        """Who is calling comes first, and then their limit. He once told somebody he didn't know that it was "over the limit
        on this account"."""
        if self.verified and self.customer:
            return self._over_limit_already(amount_usd, kind)
        if amount_usd <= MAX_USD and asks_what_it_costs(self.caller_turns[self.known_since :]):
            return None  # The price list is the same for everybody.
        self.asked_for = {"kind": kind or "send_dollars", **asked, "worth": amount_usd}
        self.stage = "verification"
        return PolicyResult(False, WHO_FIRST, stage=self.stage)

    def _over_limit_already(self, amount_usd: float, kind: str = "") -> PolicyResult | None:
        """Said before there is a price. On 2026-12-20 a verified caller got a quote for $25,000, and heard only after it
        that it was over the limit."""
        over = self._limit_gate(amount_usd, kind)
        if over:
            self._drop_prepared()
            self.current_quote = None
            self.open_quotes.clear()
        return over

    def _quoted(self, quote: dict[str, Any]) -> PolicyResult:
        if self.prepared and not self._same_as_prepared(quote):
            self._drop_prepared()
        elif self.prepared and (read_out := self.payments.get_quote(self.prepared.quote_id)) and float(read_out["expires_at"]) - self.clock.now() > self.quote_ttl_seconds / 2:
            quote = read_out  # What he has read out is what goes out, so the page shows that and no newer rate. Unless a yes might come too late for it.
        self.current_quote = quote
        self.open_quotes.add(quote["quote_id"])
        self.stage = "quoting"
        return PolicyResult(True, "quote issued", data=quote, stage=self.stage)

    def _same_as_prepared(self, quote: dict[str, Any], sent: PreparedTransfer | None = None) -> bool:
        sent = sent or self.prepared
        return bool(sent) and (quote["amount_usd"], quote["corridor_id"], quote.get("coin_amount", 0.0), quote.get("pay_from", "")) == (
            sent.amount_usd, sent.corridor_id, sent.coin_amount, sent.pay_from
        )

    def _coin_quote(
        self, kind: str, coin: str, amount_usd: float | None, coin_amount: float | None, from_coin: str = "", from_amount: float | None = None
    ) -> PolicyResult:
        if kind not in coins.ACTIONS:
            return PolicyResult(False, "say whether it is send_coin, buy_coin or sell_coin", stage=self.stage)
        named = coins.which(coin)
        if not named:
            return PolicyResult(False, "unsupported coin; use BTC, ETH, USDT or USDC", stage=self.stage)
        usd, amount = None, None
        give = (coins.which(from_coin) or [""])[0] if kind == coins.SWAP else ""
        if kind == coins.SWAP and give in ("", named[0]):
            return PolicyResult(False, "unsupported coin; use BTC, ETH, USDT or USDC", stage=self.stage)
        prices = self.payments.coin_rates(named[0], give)
        price = prices[named[0]]["mid"]
        given = None
        if give and from_amount not in (None, 0):
            given = coins.as_amount(from_amount)
            if given:
                given = coins.rounded(give, given)
                usd = round(given * prices[give]["mid"], 2)
        elif coin_amount not in (None, 0):
            amount = coins.as_amount(coin_amount)
        elif amount_usd is not None:
            money = parse_money(amount_usd)
            usd = None if money is None else float(money)
        said = {"coin": named[0], "amount_usd": amount_usd, "coin_amount": coin_amount, "from_coin": give, "from_amount": from_amount}
        if usd is None and amount is None and not any(_far_over(said[key]) for key in ("amount_usd", "coin_amount", "from_amount")):
            return PolicyResult(False, "amount must be a finite number with at most 2 decimals", stage=self.stage)
        worth = usd if usd is not None else amount * price if amount is not None else float("inf")
        if worth < LEAST_COIN_USD:
            return PolicyResult(False, f"under the smallest coin amount, ${LEAST_COIN_USD:.0f}", stage=self.stage)
        refused = self._before_a_price(worth, {key: value for key, value in said.items() if value}, kind)
        if refused:
            return refused
        return self._quoted(self.payments.create_coin_quote(
            kind, named[0], usd, amount, self.quote_ttl_seconds, give, prices=prices, from_amount=given
        ))

    def said_an_amount(self) -> bool:
        """Any number but the ID and the phone digits. "Juan in Colombia" once got a quote for $100."""
        said = hearing.without_other_money(" ".join(coins.plain(turn) for turn in self.caller_turns[self.known_since :]))  # "A quarter of a bitcoin."
        ours = {_digits_of(str(self.customer["customer_id"])), str(self.customer["phone_last4"])} if self.customer else set()
        return bool(_AMOUNT_WORD.search(said) or extract_money(said)) or any(f"{number:g}" not in ours for number in extract_numbers(said))

    def _meant(self, at: int) -> str:
        """What the caller said in one turn, with the question when it was a yes to one: "Is it for Ana Ruiz?", "Yes"."""
        said = self.caller_turns[at]
        question = self.asked.get(at, "")
        if "a different person from" in question:
            return said  # The question mentions two people. A yes doesn't supply either name.
        return f"{said} {question}" if question and AGREES.match(said) else said

    def recipient_relation(self) -> str:
        for turn in reversed(self.caller_turns[self.sent_at_turn:]):
            if match := _TO_RELATIVE.search(turn):
                return match["relation"].lower()
        return ""

    def said_the_name(self, name: str) -> bool:
        """The caller said who it's for. On a live call "my sister in Panama" became the saved contact who lives there."""
        turns = self.caller_turns
        if self.prepared and self.prepared.recipient_name == name and not _TO_RELATIVE.search(turns[-1]):
            return True
        # "It's for my sister", after they've named her, says who she is, and names nobody else.
        since = max((at for at in range(self.sent_at_turn, len(turns)) if _TO_RELATIVE.search(turns[at]) and not (at > self.sent_at_turn and _only_says_who(turns[at]))), default=0)
        heard_turns = [self._meant(at) for at in range(since, len(turns))]
        if name.strip().lower() in countries.PAYOUT_NAMES:
            # A country in the destination slot is not evidence of a recipient.
            heard_turns = [
                turn if re.search(r"\b(?:who|name)\b", self.asked.get(at, ""), re.I)
                and turn.lower().strip(" .!?") in countries.ALSO_NAMES else _COUNTRY.sub(" ", turn)
                for at, turn in enumerate(heard_turns, since)
            ]
        said = " ".join(heard_turns).lower()
        said = re.sub(r"\b(?:[^\W\d_][\s.,-]+){2,}[^\W\d_]\b", lambda m: re.sub(r"[\s.,-]", "", m.group(0)), said)  # "M A R I A".
        words = re.findall(r"[^\W\d_]+", said)
        words += [one + two for one, two in zip(words, words[1:])]  # "Oh kafor".
        parts = [part for part in re.findall(r"[^\W\d_]+", name.lower()) if len(part) > 1 and part not in _TITLES]
        heard = [any(word == part or (len(word) > 2 and SequenceMatcher(None, word, part).ratio() >= 0.7) for word in words) for part in parts]
        if not parts or all(heard):
            return True  # Without a name at all, `prepare_transfer` refuses by itself.
        saved = self.crm.contacts(str(self.customer["customer_id"])) if self.customer else []
        return heard[0] and any(person["name"].lower() == name.strip().lower() for person in saved)  # "Maria" is enough for a saved one.

    def said_coins(self) -> bool:
        """The last amount they gave was in a coin. "200 USDT" once got a quote for 200 dollars."""
        if self.about == "dollars":
            return False
        for at in range(len(self.caller_turns) - 1, self.sent_at_turn - 1, -1):
            if self.places[at].afresh:
                return bool(coins.counted(coins.plain(where.after_starting_over(self.caller_turns[at]))))
            said = coins.plain(self._meant(at))
            if coins.DOLLARS.search(coins.COIN.sub(" ", said)):
                return False
            if coins.counted(said):
                return True
        return False

    def get_payment_status(self, payment_id: str) -> PolicyResult:
        if not self.verified or not self.customer:
            self.stage = "verification"
            return PolicyResult(False, "unverified caller", stage=self.stage)
        payment_text = _as_text(payment_id)
        if payment_text is None or not payment_text.strip():
            return PolicyResult(False, "payment id is required", stage=self.stage)
        payment = self.payments.get_payment(payment_text.strip())
        if not payment:
            return PolicyResult(False, "payment not found", stage=self.stage)
        if payment["customer_id"] != self.customer["customer_id"]:
            return PolicyResult(False, "payment does not belong to this caller", stage=self.stage)
        self.stage = "status"
        return PolicyResult(True, "payment found", data=payment, stage=self.stage)

    def prepare_transfer(
        self,
        quote_id: str,
        recipient_name: str,
        recipient_account_last4: str = "",
        amount_usd: float | None = None,
    ) -> PolicyResult:
        gate = self._money_gates()
        if gate:
            return gate
        quote_text = _as_text(quote_id)
        recipient_text = _as_text(recipient_name)
        last4_text = _as_text(recipient_account_last4) if recipient_account_last4 not in (None, "") else ""
        if quote_text is None or not quote_text.strip():
            return PolicyResult(False, "quote id is required", stage=self.stage)
        if recipient_text is None:
            return PolicyResult(False, "recipient name is required", stage=self.stage)
        if last4_text is None:
            return PolicyResult(False, "recipient account is invalid", stage=self.stage)
        quote = self.payments.get_quote(quote_text.strip())
        if not quote:
            return PolicyResult(False, "quote not found", stage=self.stage)
        if quote["quote_id"] not in self.open_quotes:
            return PolicyResult(False, CHANGED, stage=self.stage)
        if self._quote_expired(quote):
            self.stage = "quoting"
            return PolicyResult(False, "expired quote", data={"quote_id": quote_text}, stage=self.stage)
        if amount_usd is not None:
            parsed = parse_money(amount_usd)
            if parsed is None or parsed != parse_money(quote["amount_usd"]):
                return PolicyResult(False, "the amount isn't the one on the quote", stage=self.stage)
        limit_gate = self._limit_gate(quote["amount_usd"], quote.get("kind", ""))
        if limit_gate:
            return limit_gate
        recipient = recipient_text.strip()
        if quote.get("kind") == coins.SEND:
            saved = self.crm.contacts(str(self.customer["customer_id"])) if self.customer else []
            person = coins.contact(recipient_text, saved)
            refused = self._coin_destination_gate(recipient, person)
            if refused:
                return refused
            if person is None and not _looks_like_a_name(recipient):
                return self._no_name("recipient name is required")
            recipient = person["name"] if person else recipient
        elif quote.get("kind"):
            recipient = ""  # A swap goes to nobody.
        elif not _looks_like_a_name(recipient):
            return self._no_name("recipient name is required")
        if recipient and _NOT_A_NAME.match(recipient):
            return self._no_name("that isn't a name; ask what the recipient's name is")
        relation = self.recipient_relation() if recipient else ""
        previous = self.relatives.get(relation)
        if previous and previous.casefold() != recipient.casefold():
            old, new = previous.split()[0], recipient.split()[0]
            if old.casefold() == new.casefold():
                old, new = previous, recipient
            question = f"Is {new} a different person from {old}?"
            if self.asked.get(len(self.caller_turns) - 1) != question or not re.fullmatch(
                r"\s*(?:yes|yeah|yep|correct|right)(?:,? (?:she|he) is)?[.! ]*", self.caller_turns[-1], re.I
            ):
                refusal = self._no_name("check the change of recipient before preparing")
                refusal.data["recipient_question"] = question
                return refusal
        if quote.get("kind") == coins.SEND:
            quote, wrong = self._on_a_network(quote, recipient, person)
            if wrong:
                return wrong
        short = self._balance_gate(quote, recipient)
        if short:
            return short
        scam = self._scam_gate()
        if scam:
            return scam
        last4 = "".join(ch for ch in last4_text if ch.isdigit())[-4:]
        # The same one again: a change the caller asked for in between is still open.
        amount_since = prepared_at_turn = len(self.caller_turns)
        for earlier in (self.prepared, self.dropped):
            if earlier and self._same_as_prepared(quote, earlier):
                amount_since = min(amount_since, earlier.amount_since)
                if earlier.recipient_name == recipient and earlier.network in ("", quote.get("network")):
                    prepared_at_turn = min(prepared_at_turn, earlier.prepared_at_turn)
        self._transfer_seq += 1
        transfer_id = f"PREP-{self._transfer_seq:04d}"
        readback = (
            f"Please confirm: send {_dollars(quote['amount_usd'])} to {recipient} in {countries.spoken(quote['destination_name'])}, "
            f"the fee is ${quote['fee_usd']:,.2f}, and they receive {_plain_amount(quote['receive_amount'])} "
            f"{SPOKEN_CURRENCY.get(quote['receive_currency'], quote['receive_currency'])}. {self._which_pocket(quote)}Shall I send it?"
            if not quote.get("kind")
            else _coin_readback(quote, recipient, self._address_line(quote, recipient), self._which_pocket(quote))
        )
        self.prepared = PreparedTransfer(
            transfer_id=transfer_id,
            quote_id=quote["quote_id"],
            amount_usd=quote["amount_usd"],
            send_currency=quote["send_currency"],
            receive_currency=quote["receive_currency"],
            fee_usd=quote["fee_usd"],
            recipient_name=recipient,
            recipient_account_last4=last4,
            destination_name=quote["destination_name"],
            readback=readback,
            prepared_at_turn=prepared_at_turn,
            amount_since=amount_since,
            corridor_id=quote["corridor_id"],
            kind=quote.get("kind", ""),
            coin=quote.get("coin", ""),
            coin_amount=quote.get("coin_amount", 0.0),
            pay_from=quote.get("pay_from", ""),
            give=(quote["from_coin"], quote["from_amount"]) if quote.get("from_coin") else None,
            network=quote["network"] if quote.get("kind") == coins.SEND else "",
        )
        self.current_quote = quote
        if relation:
            self.relatives[relation] = recipient
        heads_up = self._heads_up(quote, recipient)
        self.agent_speech = ""
        self.readback_spoken = False
        self.readback_played = False
        self.readback_played_at = None
        self.stage = "readback"
        return PolicyResult(
            True,
            "read-back required before confirm",
            data={
                "transfer_id": transfer_id,
                "quote_id": quote["quote_id"],
                "amount_usd": quote["amount_usd"],
                "send_currency": quote["send_currency"],
                "receive_currency": quote["receive_currency"],
                "fee_usd": quote["fee_usd"],
                "recipient_name": recipient,
                "recipient_account_last4": last4,
                "destination_name": quote["destination_name"],
                "rate": quote["rate"],
                "receive_amount": quote["receive_amount"],
                "eta_minutes": quote["eta_minutes"],
                **{key: quote[key] for key in _COIN_FACTS if key in quote},
                "ways": len(quote.get("routes") or ()) or 3,
                "readback": readback,
                **({"heads_up": " ".join(line for _, line in heads_up), "slips": [which for which, _ in heads_up]} if heads_up else {}),
            },
            stage=self.stage,
        )

    def _which_pocket(self, quote: dict[str, Any]) -> str:
        """Said when the bank pays, and when the balance does and the caller has named the bank or a card: a choice heard wrongly mustn't stay unsaid."""
        if quote.get("pay_from") == funding.BANK:
            return f"It comes from your bank by ACH, and takes about {funding.how_long(quote['eta_minutes'])}. "
        said = [turn for turn in self.caller_turns[self.sent_at_turn :] if not funding.ASKS_FROM_WHERE.search(turn)]
        named = any(funding.NAMES_ANOTHER_SOURCE.search(turn) or re.search(r"\b(?:from|out of) my balance\b", turn, re.IGNORECASE) for turn in said)
        return f"{funding.FROM_BALANCE} " if named and quote.get("kind", "") in ("", coins.BUY) else ""

    def _coin_destination_gate(self, supplied: str, person: dict[str, Any] | None = None) -> PolicyResult | None:
        """Check independent evidence. A tool argument can't override the caller or the address book."""
        place = countries.blocked(supplied) or countries.blocked(person.get("place") or "" if person else "")
        if not place:
            place = countries.destination(self.caller_turns[self.sent_at_turn :])
        if place not in countries.BLOCKED:
            return None
        self._drop_prepared()
        self.current_quote = None
        self.wanted = {}
        self.stage = "refused"
        return PolicyResult(False, countries.REFUSAL, {"explanation": countries.refusal(place)}, self.stage)

    def _on_a_network(
        self, quote: dict[str, Any], recipient: str, person: dict[str, Any] | None
    ) -> tuple[dict[str, Any], PolicyResult | None]:
        """The quote on a network the address can take, or the coins are lost: the one the caller named, or the best of them.
        A new address is made for the network it goes on."""
        coin = quote["coin"]
        known = person["coins"].get(coin, "") if person else ""
        ours = routes.networks_of(coin)
        takes = coins.networks_taken(person, coin) if person and known else ours
        since = max(self.sent_at_turn, self.network_heard_at)
        named = coins.network_named(self.caller_turns[since:]) or (
            self.network_kept[2] if self.network_kept[:2] == (coin, recipient) else ""
        )
        if named and named not in takes:
            self.network_heard_at, self.network_kept = len(self.caller_turns), ("", "", "")  # Said once. What they say next is heard afresh.
            self._drop_prepared()  # A yes to the network he offers instead is no yes to what was read back before.
            self.dropped = None
            data = {**self._holds(), "saved_contact": recipient if known else "", "coin": coin, "network": named, "networks": list(takes)}
            why = "the saved address can't take that network" if named in ours else "we don't send that coin on that network"
            return quote, PolicyResult(False, why, data=data, stage=self.stage)
        before = quote["network"]
        quote = {**quote, **self.payments.send_on(quote["quote_id"], takes, named)}
        quote["network_asked"] = bool(named)
        quote["network_moved"] = not named and quote["network"] != before
        # For the page. They aren't spoken.
        quote["new_address"] = not known
        quote["address_end"] = known or self.new_addresses.setdefault((recipient.lower(), coin, quote["network"]), coins.made_up_address())
        quote["place"] = person["place"] if person and person["place"] else self.country_said()
        return quote, None

    def _address_line(self, quote: dict[str, Any], recipient: str) -> str:
        """Why it goes on another network than the one quoted: said before the read-back, so the new fee is no surprise."""
        if not quote.get("network_moved"):
            return ""
        takes = [way["network"] for way in quote["routes"]]
        first, coin = recipient.split()[0], quote["coin_name"]
        if len(takes) == 1:
            return f"{first}'s saved {coin} address takes only the {takes[0]} network, so it goes on that one. "
        return f"{first}'s saved {coin} address takes the {coins.list_of(takes)} networks, so it goes on the {quote['network']} network. "

    def _scam_gate(self) -> PolicyResult | None:
        """Somebody seems to be pushing the caller to pay, so nothing is set up before they say whose idea it is."""
        if not (self.whose_idea or slips.pressed(self.caller_turns[self.cleared_at :])):
            return None
        if self.whose_idea == "asked":
            since = self.caller_turns[self.scam_asked_at :]
            self.whose_idea = slips.whose_idea(since) or ("told" if len(since) > 1 else "asked")
            if self.whose_idea == "own":  # For this one. What they say later is heard afresh.
                self.whose_idea, self.cleared_at = "", len(self.caller_turns)
                return None
        elif not self.whose_idea:
            self.whose_idea = "told" if slips.told_already(self.caller_turns[self.cleared_at :]) else "asked"
            self.scam_asked_at = len(self.caller_turns)
        self._drop_prepared()
        if self.whose_idea == "told":
            self.stage = "refused"
            return PolicyResult(False, "somebody told the caller to send it", stage=self.stage)
        return PolicyResult(False, "sounds like a scam; prepare it again once they say whose idea it is", stage=self.stage)

    def country_said(self, since: int = 0) -> str:
        """The last country they gave for this transfer. Only their own words count: "in" is a tool's word for India."""
        denied: set[str] = set()
        for heard in reversed(self.places[max(since, self.sent_at_turn) :]):
            if heard.unsure:
                return ""
            if heard.country and heard.country not in denied:
                return heard.country
            denied |= heard.denied
            if heard.domestic or heard.afresh:
                return ""
        return ""

    def _corridor(self, destination: str) -> dict[str, Any] | None:
        """The model may pass on "London", as the caller said it."""
        found = self.payments.find_corridor(destination.strip())
        city = "" if found else where.read(destination, "Where is it going?").country
        return self.payments.find_corridor(city) if city else found

    def said_destination(self, destination: str) -> bool:
        """The caller gave that country, if not in so many words: "Isreal". One we don't send to gets its own no, with the list."""
        corridor = self._corridor(destination)
        if not corridor:
            return bool(destination.strip())
        country = corridor["destination_name"]
        for at in range(len(self.places) - 1, self.sent_at_turn - 1, -1):
            heard = self.places[at]
            if country in heard.denied or heard.unsure:
                return False
            if country in heard.given or where.sounds_like(country, self.caller_turns[at]):
                return True
            if heard.given or heard.domestic or heard.afresh:
                return False
        return False

    def _heads_up(self, quote: dict[str, Any], recipient: str) -> list[tuple[str, str]]:
        """What looks like a slip, said once for each transfer: a warning repeated with every read-back is no longer heard."""
        assert self.customer is not None
        who = str(self.customer["customer_id"])
        place = quote["destination_name"]
        if quote.get("kind") == coins.SEND:
            place = self.country_said(self.off_at)
        found = slips.find(
            recipient, place, float(quote["amount_usd"]), quote.get("coin") or "USD",
            self.crm.contacts(who), self.crm.sent_today(who),
        )
        about = (recipient, quote["corridor_id"], quote["amount_usd"], len(self.crm.sent_today(who)))
        new = [slip for slip in found if (*about, slip[0]) not in self.warned]
        self.warned |= {(*about, which) for which, _ in new}
        return new

    def confirm_transfer(
        self,
        transfer_id: str,
        amount_usd: float | None = None,
        recipient_name: str | None = None,
    ) -> PolicyResult:
        transfer_text = _as_text(transfer_id)
        if transfer_text is None or not transfer_text.strip():
            return PolicyResult(False, "transfer id is required", stage=self.stage)
        if self.verified and self.confirmed_transfer and self.confirmed_transfer["transfer_id"] == transfer_text.strip():
            self.stage = "confirmed"
            return PolicyResult(
                True,
                "already confirmed",
                data={**self.confirmed_transfer, "idempotent": True},
                stage=self.stage,
            )
        gate = self._money_gates()
        if gate:
            return gate
        if not self.prepared:
            return PolicyResult(False, "no read-back on file", stage=self.stage)
        if transfer_text.strip() != self.prepared.transfer_id:
            return PolicyResult(False, "unknown prepared transfer", stage=self.stage)
        if self.prepared.kind == coins.SEND:
            saved = self.crm.contacts(str(self.customer["customer_id"]))
            person = coins.contact(self.prepared.recipient_name, saved)
            refused = self._coin_destination_gate(_as_text(recipient_name) or "", person)
            if refused:
                return refused
        quote = self.payments.get_quote(self.prepared.quote_id)
        if not quote or self._quote_expired(quote):
            return PolicyResult(False, "expired quote", stage=self.stage)
        if amount_usd is not None:
            parsed = parse_money(amount_usd)
            if parsed is None or parsed != parse_money(self.prepared.amount_usd):
                return PolicyResult(False, "changed amount after the read-back", stage=self.stage)
        if recipient_name and self.prepared.kind not in coins.SWAPS:
            recipient_text = _as_text(recipient_name)
            if recipient_text is None or recipient_text.strip() != self.prepared.recipient_name:
                return PolicyResult(False, "changed amount after the read-back", stage=self.stage)
        if not self._same_as_prepared(quote) or quote["fee_usd"] != self.prepared.fee_usd:
            return PolicyResult(False, "changed amount after the read-back", stage=self.stage)
        if self.current_quote and self.current_quote["quote_id"] != self.prepared.quote_id:
            if not self._same_as_prepared(self.current_quote):
                return PolicyResult(False, "changed amount after the read-back", stage=self.stage)
        if not self.readback_played or self.readback_played_at is None:
            self.stage = "readback"
            return PolicyResult(False, "read-back was not played to the end", stage=self.stage)
        later_turns = self.caller_turns[self.readback_played_at :]
        more = [turn for turn in later_turns if not self._clear_yes(turn)]  # "Yes, that one" isn't a dollar.
        since = [turn for turn in self.caller_turns[self.prepared.prepared_at_turn :] if not self._clear_yes(turn)]
        earlier = [turn for turn in self.caller_turns[self.prepared.amount_since :] if not self._clear_yes(turn)]
        if self._later_turn_changed_amount(more) or self._asked_for_another(since) or self._asked_for_another(earlier, only="amount"):
            return PolicyResult(False, "changed amount after the read-back", stage=self.stage)
        if self.prepared.network and coins.network_named(self.caller_turns[self.prepared.prepared_at_turn :]) not in ("", self.prepared.network):
            return PolicyResult(False, "changed amount after the read-back", stage=self.stage)  # "Yes, on Base", to one on Solana.
        if not later_turns or not self._clear_yes(later_turns[-1]):
            self.stage = "awaiting_yes"
            return PolicyResult(False, "no explicit yes", stage=self.stage)
        if not all(self._clear_yes(turn) for turn in later_turns):
            # A yes that follows a no, a question or a change may be a yes to something else.
            self.stage = "readback"
            return PolicyResult(False, "something else was said since the read-back; prepare it again", stage=self.stage)
        limit_gate = self._limit_gate(self.prepared.amount_usd, self.prepared.kind) or self._balance_gate(quote)
        if limit_gate:
            return limit_gate
        assert self.customer is not None
        created = self.payments.create_transfer(
            {
                "transfer_id": self.prepared.transfer_id,
                "customer_id": self.customer["customer_id"],
                "quote_id": self.prepared.quote_id,
                "corridor_id": self.prepared.corridor_id,
                "amount_usd": self.prepared.amount_usd,
                "fee_usd": self.prepared.fee_usd,
                "recipient_name": self.prepared.recipient_name,
                "recipient_account_last4": self.prepared.recipient_account_last4,
                "eta_minutes": quote["eta_minutes"],
                **{key: quote[key] for key in _COIN_FACTS if key in quote},
            }
        )
        self.crm.move(self.customer["customer_id"], _changes(quote))
        debit = getattr(self.crm, "debit_daily", None)
        if callable(debit):
            debit(self.customer["customer_id"], self.prepared.amount_usd)
        self.customer["daily_remaining_usd"] = round(
            float(self.customer["daily_remaining_usd"]) - self.prepared.amount_usd, 2
        )
        resume = {}
        if self.wanted and self.prepared.kind in (coins.BUY, coins.SWAP) and self.prepared.coin == self.wanted["coin"]:
            self.network_kept = (self.wanted["coin"], self.wanted["name"], self.wanted.pop("network", ""))
            resume, self.wanted = {"next": funding.back_to(self.wanted), "resume": self.wanted}, {}
        elif self.prepared.kind not in coins.SWAPS:
            self.network_kept = ("", "", "")
        self.crm.note_sent(self.customer["customer_id"], self.prepared.recipient_name, self.prepared.coin or "USD", self.prepared.amount_usd)
        made = self.new_addresses.pop((self.prepared.recipient_name.lower(), self.prepared.coin, self.prepared.network), "")
        if made:
            self.crm.save_address(
                self.customer["customer_id"], self.prepared.recipient_name, self.prepared.coin, made, self.country_said(), self.prepared.network
            )
        if self.prepared.kind not in coins.SWAPS:
            self.last_sent = ("", "") if self.prepared.kind else (self.prepared.destination_name, self.prepared.recipient_name)
        self.sent_at_turn = len(self.caller_turns)
        self.about = ""
        self.open_quotes.clear()  # Nothing is waiting for a yes any more.
        self.current_quote = None
        self._drop_prepared()
        self.dropped = None
        self.confirmed_transfer = created
        self.stage = "confirmed"
        return PolicyResult(True, "transfer confirmed", data={**created, **self._holds(), **resume}, stage=self.stage)

    def hand_off_to_human(self, reason: str = "") -> PolicyResult:
        reason_text = _as_text(reason) if reason not in (None, "") else ""
        if reason_text is None:
            return PolicyResult(False, "hand-off reason is invalid", stage=self.stage)
        self.handed_off = True
        self.stage = "handed_off"
        return PolicyResult(
            True,
            "handed off to a person",
            data={"reason": reason_text or "caller requested a person"},
            stage=self.stage,
        )

    def operator_note(self) -> str | None:
        if not self.customer:
            return None
        if self.customer.get("sanctions_hold"):
            return "sanctions hold"
        if self.customer.get("kyc_status") != "complete":
            return "KYC incomplete"
        return None

    def _verify_failed(self, tried: str) -> PolicyResult:
        self.verified = False
        self.customer = None
        self._drop_transfer_state()
        self.stage = "verification"
        self.verify_failures += 1
        if self.tries:
            self.tries.tried(tried, False)
        if self.verify_failures >= 3 or (self.tries and self.tries.locked(tried)):
            self.verify_locked = True
            return PolicyResult(
                False,
                "identity could not be verified; a person must continue",
                stage=self.stage,
            )
        return PolicyResult(False, "identity could not be verified", stage=self.stage)

    def _drop_transfer_state(self) -> None:
        self.current_quote = None
        self.confirmed_transfer = None
        self._drop_prepared()
        self.dropped, self.last_sent = None, ("", "")

    def _no_name(self, reason: str) -> PolicyResult:
        """What was read back before went to somebody else, so it isn't waiting for a yes any more. On 2026-12-20 the page
        went on asking for one: "Say yes to send $3,000.00 to India"."""
        self._drop_prepared()
        if self.stage in ("readback", "awaiting_yes"):
            self.stage = "quoting"
        return PolicyResult(False, reason, stage=self.stage)

    def _drop_prepared(self) -> None:
        self.dropped = self.prepared or self.dropped
        self.prepared = None
        self.agent_speech = ""
        self.readback_spoken = False
        self.readback_played = False
        self.readback_played_at = None
        self.last_agent_at_caller = 0

    def _money_gates(self) -> PolicyResult | None:
        if not self.verified or not self.customer:
            self.stage = "verification"
            return PolicyResult(False, "unverified caller", stage=self.stage)
        if self.customer["kyc_status"] != "complete":
            self.stage = "refused"
            return PolicyResult(False, "KYC incomplete", stage=self.stage)
        if self.customer["sanctions_hold"]:
            self.stage = "refused"
            return PolicyResult(False, "sanctions hold", stage=self.stage)
        return None

    def _balance_gate(self, quote: dict[str, Any], recipient: str = "") -> PolicyResult | None:
        """Nobody can send or swap what they haven't got, the fee included. What would cover it goes with the no."""
        assert self.customer is not None
        held = (self.crm.get_customer(self.customer["customer_id"]) or self.customer).get("balances")
        if quote.get("pay_from") == funding.BANK and not self.customer.get("bank"):
            self.stage = "refused"
            return PolicyResult(False, "no linked bank", stage=self.stage)
        if held is None:
            return None
        for what, change in _changes(quote).items():
            if round(held.get(what, 0.0) + change, 8) < 0:
                self.stage = "refused"
                found = funding.offer(
                    quote, held, bool(self.customer.get("bank")), recipient, float(self.customer["daily_remaining_usd"])
                )
                self.wanted = found.pop("wanted", {})
                if self.wanted and quote.get("network_asked"):
                    self.wanted["network"] = quote["network"]
                return PolicyResult(False, "not enough in the account", data={"short_of": what, **self._holds(), **found}, stage=self.stage)
        return None

    def _limit_gate(self, amount_usd: float, kind: str = "") -> PolicyResult | None:
        over = self._over_the_limit(amount_usd)
        if over is None:
            return None
        self.stage = "refused"
        return PolicyResult(False, "over limit", data={**({"kind": kind} if kind else {}), **over}, stage=self.stage)

    def _over_the_limit(self, amount_usd: float) -> dict[str, Any] | None:
        """Nothing, when it isn't. `today`: too much only for what is left of today."""
        assert self.customer is not None
        limit = min(float(self.customer["per_transfer_limit_usd"]), float(MAX_USD))
        now = self.crm.get_customer(self.customer["customer_id"]) or self.customer  # Another call may have spent some.
        if amount_usd > limit:
            return {}
        return {"today": True} if amount_usd > float(now["daily_remaining_usd"]) else None

    def _quote_expired(self, quote: dict[str, Any]) -> bool:
        return self.clock.now() > float(quote["expires_at"])

    def _speech_covers_readback(self, text: str) -> bool:
        """Word for word, and last. In his own words, or after "It goes to Panama.", a yes could be to something else."""
        return bool(self.prepared) and _plain_words(text).endswith(_plain_words(self.prepared.readback))

    def _clear_yes(self, turn: str) -> bool:
        if not self.prepared:
            return False
        sent = self.prepared
        amounts = coins.yes_amounts(turn, sent.kind, sent.amount_usd, sent.fee_usd)
        if sent.coin:
            turn = coins.yes_words(coins.yes_on(turn, sent.network), sent.kind, sent.coin, sent.coin_amount, sent.give)
        return any(clear_yes(turn, usd, sent.fee_usd, sent.recipient_name, sent.destination_name) for usd in amounts)

    def _asked_for_another(self, turns: list[str], only: str = "") -> bool:
        """"Make it 300" needs a new transfer, even after the old one is read again. "70 or 75?" was only a question.
        What the caller said last about the amount, the country or the name is what counts."""
        assert self.prepared is not None
        if self.prepared.coin:
            if any(coins.another(turn, self.prepared.kind, self.prepared.coin, self.prepared.coin_amount, self.prepared.give, self.prepared.fee_usd) for turn in turns):
                return True
            turns = [
                turn if self._only_the_total(turn) else coins.yes_words(turn, self.prepared.kind, self.prepared.coin, self.prepared.coin_amount, self.prepared.give) for turn in turns
            ]
        ours = _plain_words(self.prepared.recipient_name).split()

        def same_person(turn: str) -> bool:
            full = [_plain_words(" ".join(name)).split() for name in _FULL_NAME.findall(turn)] + [name.split() for name in _SMALL_NAME.findall(turn)]
            if len(ours) > 1 and any(set(name) & set(ours) and not set(name) <= set(ours) for name in full):
                return False  # "It's Maria Lopez", when it's going to Maria Gonzalez.
            return any(part in _plain_words(turn).split() for part in ours)

        wanted = {
            "amount": lambda turn: bool(extract_numbers(turn)) and not self._later_turn_changed_amount([turn]),
            "country": lambda turn: [countries.PAYOUT_NAMES[p.lower()] for p in _COUNTRY.findall(turn)]
            == [self.prepared.destination_name],
            "name": same_person,
        }
        other = {
            "amount": lambda turn: self._later_turn_changed_amount([turn]),
            "country": lambda turn: bool(_COUNTRY.search(turn) and where.read(turn, "", True).given),  # "He used to live in Panama" sends nothing there.
            "name": lambda turn: bool(_TO_SOMEONE.search(turn) or _SMALL_NAME.search(turn) or _SOMEONE_INSTEAD.search(turn) and not _COUNTRY.search(turn)),
        }
        if self.prepared.coin:  # No country, and a swap has no recipient either.
            wanted = {about: wanted[about] for about in (("amount", "name") if ours else ("amount",))}
        for about, is_this in wanted.items():
            if only and about != only:
                continue
            for turn in reversed(turns):
                turn = _MY_NAME.sub(" ", turn)
                if len(turn.split()) > 3 and not _ASKS_CHANGE.search(turn) or AND_ANOTHER.search(turn) or _ALSO_ONE_MORE.search(turn):
                    continue
                said = _NOT_THIS.sub(" ", turn)
                if about != "amount" and any(is_this(no) for no in _NOT_THIS.findall(turn)):
                    return True  # "Maria Gonzalez, not Juan Perez."
                if "?" in turn and not _CAN_YOU.search(turn):
                    continue
                if is_this(said):
                    break
                if other[about](said):
                    return True
        return False

    def _only_the_total(self, turn: str) -> bool:
        """"So 252.33 altogether." He has told them that, and it's no other amount."""
        assert self.prepared is not None
        numbers, total = extract_numbers(turn or ""), self.prepared.amount_usd + self.prepared.fee_usd
        return bool(numbers) and all(abs(number - total) <= 0.021 for number in numbers) and not (NEW_AMOUNT.search(turn) or coins.which(turn))

    def _later_turn_changed_amount(self, later_turns: list[str]) -> bool:
        if not self.prepared:
            return False
        later_turns = [turn for turn in later_turns if not self._only_the_total(turn)]
        expected = float(self.prepared.amount_usd)
        known = {
            expected,
            float(self.prepared.fee_usd),
        }
        quote = self.payments.get_quote(self.prepared.quote_id) or {}
        if quote.get("receive_amount") is not None:
            known.add(float(quote["receive_amount"]))
        if quote.get("eta_minutes") is not None:
            known.add(float(quote["eta_minutes"]))
        if self.prepared.pay_from == funding.BANK:
            known.add(float(funding.ACH_DAYS))
        if self.prepared.coin:
            if any(coins.another(turn, self.prepared.kind, self.prepared.coin, self.prepared.coin_amount, self.prepared.give, self.prepared.fee_usd) for turn in later_turns):
                return True
            later_turns = [coins.yes_words(turn, self.prepared.kind, self.prepared.coin, self.prepared.coin_amount, self.prepared.give) for turn in later_turns]
            known |= {self.prepared.coin_amount, float(COINS[self.prepared.coin]["price_usd"])}
        ours = {_digits_of(str((self.customer or {}).get("customer_id") or "")), str((self.customer or {}).get("phone_last4") or "")}
        gets, rate = float(quote.get("receive_amount") or 0), float(quote.get("rate") or 0)
        for turn in later_turns:
            if self.prepared.kind == coins.SELL and _SAYS_BACK.fullmatch(turn or ""):
                turn = re.sub(rf"\b(?:{math.floor(gets)}|{math.ceil(gets)})\b(?!\.\d)", f"{gets:.2f}", turn.replace(",", ""))  # Without the cents.
            money = re.search(r"\$|\b(?:dollars?|bucks|usd)\b", turn or "", re.IGNORECASE)
            dollars = extract_numbers(hearing.without_other_money(turn or ""))
            for value in extract_numbers(hearing.without_references(turn or "")):  # After "it's invoice 2231" no yes counted any more.
                if not money and f"{value:g}" in ours:
                    continue  # "4412", once more. That's who they are, and no amount.
                back = (gets, math.floor(gets), *(() if NEW_AMOUNT.search(turn) else (round(gets),)), *(() if _MAKES_IT.search(turn) else (rate,)))
                if (value not in dollars or not money and THEY_GET.search(turn)) and value in back:
                    continue  # "27,772 rupees", of the 27,772.20 that arrive.
                if value >= 1 and not any(abs(value - item) <= 0.021 for item in known):
                    return True
        return False


_PUT_IT_RIGHT = re.compile(r"\bcorrect (?:it|them|this|that)\b(?! (?:is|was)\b)")
_NO_SIGN = re.compile("[\U0001f44e\U0001f6d1\u274c\U0001f6ab\u270b\u26d4\u274e\U0001f645]")  # Thumbs down, a stop sign, a cross.


def clear_yes(turn: str, amount_usd: float, fee_usd: float, recipient: str, country: str) -> bool:
    """A yes to this transfer and nothing else. A word that doesn't belong to a yes makes it not one."""
    if "?" in (turn or "") or "？" in (turn or ""):
        return False
    tokens = _normalise_turn(turn)
    if _PUT_IT_RIGHT.search(" ".join(tokens)) or _NO_SIGN.search(turn):
        return False  # "Correct it" sent the money.
    said_yes = bool(_YES_WORDS & set(tokens))
    if not said_yes and _ASKS_FOR_IT_AGAIN.search(" ".join(tokens)):
        return False
    if not tokens or tokens[-1] in _UNFINISHED or " ".join(tokens).endswith("yeah right"):
        return False
    if "fee" in tokens and ("confirm" in tokens or "with" not in tokens and not any(ch.isdigit() for ch in turn)):
        return False  # "Yes, confirm the fee" and "yes, just the fee" ask for something.
    agreed = said_send = named = more_than_right = False
    index = 0
    recipient_words = [part.lower() for part in recipient.replace("'", "").split()]
    country_words = [part.lower() for part in country.split()]
    while index < len(tokens):
        rest = tokens[index:]
        phrase = next((p for p in _AFFIRM if rest[: len(p.split())] == p.split()), None)
        if phrase:
            agreed = agreed or phrase not in {"no problem", "send"}
            more_than_right = more_than_right or phrase not in {"no problem", "send"} | _THAT_IS_RIGHT
            said_send = said_send or phrase == "send"
            index += len(phrase.split())
            continue
        mild = next((p for p in _MILD if rest[: len(p.split())] == p.split()), None)
        if mild and (said_yes or _SAYS_SEND.search(" ".join(tokens))):
            index += len(mild.split())
            continue
        if tokens[index] in _FILLERS or tokens[index] in {"usd", "dollar", "dollars"}:
            index += 1
            continue
        if said_yes and tokens[index] in _BESIDE_YES:
            index += 1
            if tokens[index - 1] in {"that", "this"} and tokens[index : index + 1] in (["one"], ["amount"]):
                index += 1  # "Yes, send that one."
            continue
        if recipient_words and rest[: len(recipient_words)] == recipient_words:
            named = True
            index += len(recipient_words)
            continue
        if recipient_words and tokens[index] == recipient_words[0]:
            named = True
            index += 1
            continue
        if country_words and rest[: len(country_words)] == country_words:
            named = True
            index += len(country_words)
            continue
        amount = _token_amount(tokens, index)
        if amount is None:
            return False
        value, width = amount
        is_amount, is_fee = abs(value - amount_usd) <= 0.021, abs(value - fee_usd) <= 0.021
        if not (is_amount or is_fee):
            return False
        if is_fee and not is_amount and "fee" not in tokens:
            return False  # "Yes, send 2.40."
        if not is_fee and re.match(r"(?:dollars? |usd )?fee\b", " ".join(tokens[index + width :])):
            return False  # "Yes, with the 5 dollar fee", of 5 dollars. The fee is another.
        named = True
        index += width
    # "Send 250 to Panama" again is what people say when they think they weren't heard. It isn't a yes.
    return agreed and (more_than_right or not named) or said_send and not named


_TYPED = (  # As people type it: "yess", "y", "yes pls", "ok send it asap thx".
    (r"\b(yes|yeah|yep)[shp]+\b", r"\1"),
    (r"^\s*(?:y|ye|ya|yea)\b(?=\s*$|\s+(?:send|please|pls|plz|go|do|thx|thanks)\b)", "yeah"),
    (r"^\s*k\b", "okay"),
    (r"\b(?:pls|plz|plse|pleas)\b", "please"),
    (r"\b(?:thx|tks|thks|ty|tnx)\b", "thanks"),
    (r"\basap\b", "now"),
)


def _normalise_turn(turn: str) -> list[str]:
    text = unicodedata.normalize("NFKC", turn or "")
    text = text.replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')
    text = text.lower().replace("'", "")
    text = re.sub(r"(?<=\d),(?=\d)", "", text)
    text = re.sub(r"[^\w\s.$]", " ", text)
    text = re.sub(r"\.(?!\d)", " ", text)  # Also behind a number: "Yes, send $333.33."
    for short, word in _TYPED:
        text = re.sub(short, word, text)
    return [token for token in text.split() if token]


def _token_amount(tokens: list[str], index: int) -> tuple[float, int] | None:
    token = tokens[index].replace("$", "").replace(",", "")
    try:
        return float(token), 1
    except ValueError:
        pass
    words = []
    cursor = index
    while cursor < len(tokens) and tokens[cursor] in {
        "zero", "oh", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
        "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen",
        "eighteen", "nineteen", "twenty", "thirty", "forty", "fifty", "sixty", "seventy",
        "eighty", "ninety", "hundred", "thousand", "and", "point",
    }:
        words.append(tokens[cursor])
        cursor += 1
    if not words:
        return None
    if (
        len(words) == 2
        and words[0] in {"one", "two", "three", "four", "five", "six", "seven", "eight", "nine"}
        and words[1] in {"twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"}
        and cursor < len(tokens)
        and tokens[cursor] in {"dollar", "dollars"}
    ):
        ones = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9}
        tens = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}
        return float(ones[words[0]] * 100 + tens[words[1]]), 2
    from app.numbers import extract_numbers

    values = extract_numbers(" ".join(words))
    if not values:
        return None
    return values[0], cursor - index


def _as_text(value: object) -> str | None:
    if isinstance(value, str):
        return value
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float, Decimal)):
        return str(value)
    return None


_DIGIT_ONES = {
    "zero": "0",
    "oh": "0",
    "one": "1",
    "two": "2",
    "three": "3",
    "four": "4",
    "five": "5",
    "six": "6",
    "seven": "7",
    "eight": "8",
    "nine": "9",
}
_DIGIT_TEENS = {
    "ten": "10",
    "eleven": "11",
    "twelve": "12",
    "thirteen": "13",
    "fourteen": "14",
    "fifteen": "15",
    "sixteen": "16",
    "seventeen": "17",
    "eighteen": "18",
    "nineteen": "19",
}
_DIGIT_TENS = {
    "twenty": "2",
    "thirty": "3",
    "forty": "4",
    "fifty": "5",
    "sixty": "6",
    "seventy": "7",
    "eighty": "8",
    "ninety": "9",
}


_SOUNDS_LIKE = {"for": "four", "fore": "four", "to": "two", "too": "two", "won": "one", "ate": "eight", "tree": "three"}
_HEARD_RUN = re.compile(
    rf"\b(?:(?:{'|'.join([*_SOUNDS_LIKE, *_DIGIT_ONES, *_DIGIT_TEENS])})\s+){{2,3}}(?:{'|'.join([*_DIGIT_ONES, *_DIGIT_TEENS])})\b", re.IGNORECASE
)


def digits_misheard(text: str) -> str:
    """"For for one two", as speech to text may write 4412. Three or four in a row, and the last a real digit."""
    def mend(run: re.Match[str]) -> str:
        words = run.group(0).split()
        return " ".join(_SOUNDS_LIKE.get(word.lower(), word) for word in words)
    return _HEARD_RUN.sub(mend, text)


def caller_digit_stream(turns: list[str]) -> str:
    text = digits_misheard(" ".join(turns or []).lower().replace("-", " "))
    tokens = re.findall(r"[a-z]+|\d+", text)
    digits: list[str] = []
    index = 0
    while index < len(tokens):
        token = tokens[index]
        if token.isdigit():
            digits.append(token)
            index += 1
            continue
        if tokens[index + 1 : index + 2] == ["thousand"] and token in _DIGIT_ONES:  # "One thousand and one" for 1001.
            end = index + (3 if tokens[index + 2 : index + 3] == ["and"] else 2)
            last = _digit_piece(tokens[end]) if end < len(tokens) else None
            if last and len(last) <= 2:
                digits.append(f"{_DIGIT_ONES[token]}{last:0>3}")
                index = end + 1
                continue
        if token == "double" and index + 1 < len(tokens):
            nxt = _one_digit_token(tokens[index + 1])
            if nxt is not None:
                digits.append(nxt * 2)
                index += 2
                continue
        if not _spoken_digit_run(tokens, index):
            index += 1
            continue
        if token in _DIGIT_TENS and index + 1 < len(tokens) and tokens[index + 1] in _DIGIT_ONES:
            ones = _DIGIT_ONES[tokens[index + 1]]
            if ones != "0":
                digits.append(_DIGIT_TENS[token] + ones)
                index += 2
                continue
        piece = _digit_piece(token)
        if piece:
            digits.append(piece)
        index += 1
    return "".join(digits)


def _spoken_digit_run(tokens: list[str], index: int) -> bool:
    """A lone number word, as in 'last four', is not a spoken digit."""
    token = tokens[index]
    if token in _DIGIT_TENS or token in _DIGIT_TEENS:
        return True
    if token not in _DIGIT_ONES and token != "double":
        return False
    previous = tokens[index - 1] if index else ""
    following = tokens[index + 1] if index + 1 < len(tokens) else ""
    neighbours = {previous, following}
    return bool(neighbours & (set(_DIGIT_ONES) | set(_DIGIT_TENS) | set(_DIGIT_TEENS) | {"double"}))


def _one_digit_token(token: str) -> str | None:
    if token.isdigit() and len(token) == 1:
        return token
    return _DIGIT_ONES.get(token)


def _digit_piece(token: str) -> str | None:
    if token.isdigit():
        return token
    if token in _DIGIT_ONES:
        return _DIGIT_ONES[token]
    if token in _DIGIT_TEENS:
        return _DIGIT_TEENS[token]
    if token in _DIGIT_TENS:
        return _DIGIT_TENS[token] + "0"
    return None


def _far_over(value: object) -> bool:
    """More than anybody can send at once, which `parse_money` takes for no amount at all."""
    try:
        return MAX_USD < Decimal(str(value).strip().replace(",", "").replace("$", "")) < Decimal("1e18")
    except ArithmeticError:
        return False


def _digits_of(value: str) -> str:
    return "".join(ch for ch in value if ch.isdigit())


def _full_id(value: Any) -> Any:
    """Callers say "1001", or "customer 1001", and the model passes that on."""
    said = re.fullmatch(r"\W*(?:cust(?:omer)?)?\W*(?:id|number|no)?\W*(\d{4})\W*", str(value), re.IGNORECASE)
    return f"CUST-{said.group(1)}" if said else value


def _plain_words(text: str) -> str:
    return " ".join(re.findall(r"[\w$.]*\w", text.lower()))


def _caller_said_identity(turns: list[str], customer_id: str, phone_last4: str) -> bool:
    stream = caller_digit_stream(turns)
    id_digits = _digits_of(customer_id)
    phone_digits = _digits_of(phone_last4)
    if not id_digits or len(phone_digits) != 4:
        return False
    start = stream.find(id_digits)
    if start < 0:
        return False
    rest = stream[:start] + stream[start + len(id_digits) :]
    return phone_digits in rest


_COIN_FACTS = (
    "kind", "coin", "coin_name", "coin_amount", "network", "network_asked", "address_end", "new_address", "place", "from_coin", "from_amount",
    "pay_from", "route", "keeps", "why_this_way", "receive_amount", "receive_currency",
)  # fmt: skip


def _changes(quote: dict[str, Any]) -> dict[str, float]:
    """What a transfer or a swap does to the caller's balances."""
    usd, fee, kind = float(quote["amount_usd"]), float(quote["fee_usd"]), quote.get("kind", "")
    if kind == coins.SEND:
        return {quote["coin"]: -quote["coin_amount"], "USD": -fee}
    if kind == coins.BUY:
        return {"USD": -(usd + fee), quote["coin"]: quote["coin_amount"]}
    if kind == coins.SELL:
        return {quote["coin"]: -quote["coin_amount"], "USD": usd - fee}
    if kind == coins.SWAP:
        return {quote["from_coin"]: -quote["from_amount"], quote["coin"]: quote["coin_amount"], "USD": -fee}
    if quote.get("pay_from") == funding.BANK:
        return {}  # The bank pays, the fee too.
    return {"USD": -(usd + fee)}


def _coin_readback(quote: dict[str, Any], recipient: str, lead: str = "", pocket: str = "") -> str:
    coin, usd, fee = coins.named(quote["coin"], quote["coin_amount"]), _dollars(quote["amount_usd"]), f"${quote['fee_usd']:,.2f}"
    if quote["kind"] == coins.SEND:
        where = f"{recipient}, at a new {quote['coin_name']} address" if quote.get("new_address") else f"{recipient}'s saved {quote['coin_name']} address"
        if quote["coin"] in coins.DOLLAR_COINS:
            return (
                f"{lead}Please confirm: send {coin}, worth {usd}, plus a {_dollars(quote['fee_usd'])} network fee, "
                f"to {where} on the {quote['network']} network. It can't be called back. Shall I send it?"
            )
        return (
            f"{lead}Please confirm: send {coin}, worth {usd}, to {where} on the {quote['network']} network. "
            f"The fee is {fee}, and it can't be called back. Shall I send it?"
        )
    if quote["kind"] == coins.SELL:
        return f"Please confirm: swap {coin} for {usd}, less a fee of {fee}, so you get {_dollars(quote['receive_amount'])}. Shall I swap it?"
    give = usd if quote["kind"] == coins.BUY else coins.named(quote["from_coin"], quote["from_amount"])
    return f"Please confirm: swap {give} for {coin}, and the fee is {fee}. {pocket}Shall I swap it?"


def _plain_amount(amount: float) -> str:
    return f"{amount:,.2f}".removesuffix(".00")


def _dollars(amount: float) -> str:
    return f"${_plain_amount(amount)}"


_RUDE_NAME = re.compile(
    r"f+u+c+k|(?<!dik)shit(?!al\b|a\b|iz\b)|\b(?:sh1t|ass|arse|asshole|arsehole|bitch|cunt|dickhead|penis|vagina|porn|porno|nigg(?:er|a)s?|fagg?ots?|rapist|"
    r"hitler|nazis?)\b",
    re.IGNORECASE,
)


_NOT_A_NAME = re.compile(  # "Send it to my sister": the model once prepared a transfer to "Sister".
    r"(?:(?:my|his|her|our|the|your|their|a) )?(?:(?:older|elder|oldest|younger|youngest|little|big|best|good|old|dear|ex|step|twin) )?(?:mom|mum|mommy|mama|mother|dad|daddy|papa|father|parents?|brother|sister|siblings?|son|daughter|kids?|"
    r"child|children|wife|husband|spouse|partner|girlfriend|boyfriend|fianc[eé]e?|friends?|aunt|auntie|uncle|cousin|nephew|niece|family|relatives?|"
    r"grandma|grandpa|grandmother|grandfather|boss|landlord|supplier|contractor|employee|neighbou?r|recipient|receiver|beneficiary|"
    r"someone|somebody|anyone|him|her|them|me|myself|self|unknown|unnamed|name|person|customer|caller|payee)(?:[ -]in[ -]law)?\W*$",
    re.IGNORECASE,
)


_TITLES = {"mr", "mrs", "ms", "miss", "dr"}
_TO_RELATIVE = re.compile(
    r"(?:(?P<intro>\b(?:to|for|send|pay|give) )|^\s*)(?:my|our|his|her|their|a) (?:[a-z]+ ){0,2}?(?P<relation>mom|mum|mommy|mama|mother|dad|daddy|papa|father|parents?|"
    r"brother|sister|siblings?|son|daughter|kids?|child|children|wife|husband|spouse|partner|girlfriend|boyfriend|fianc[eé]e?|friends?|aunt|"
    r"auntie|uncle|cousin|nephew|niece|family|relatives?|grandma|grandpa|grandmother|grandfather|boss|landlord|neighbou?r)\b"
    r"(?(intro)|\W*$)",  # Standalone "My sister.", not "My wife and I decided it."
    re.IGNORECASE,
)


_SAYS_WHO = re.compile(r"\W*(?:(?:yes|yeah|oh|well|and|because)\W+)*(?:it's|it is|that's|that is|this is|she's|he's|she is|he is) (?:for )?(?=(?:my|our)\b)", re.IGNORECASE)


def _only_says_who(turn: str) -> bool:
    """"It's for my sister", and not "it's for my brother Juan"."""
    says = _SAYS_WHO.match(turn.replace("\u2019", "'"))
    return bool(says and _NOT_A_NAME.match(turn[says.end() :]))


def _looks_like_a_name(text: str) -> bool:
    """He says this name aloud, so it has to be one: words of letters, not a message somebody wants read out."""
    words = text.split()
    return 1 <= len(words) <= 6 and len(text) <= 60 and not _RUDE_NAME.search(text) and all(re.fullmatch(r"[^\W\d_][^\W\d_'’.-]*(?:['’.-][^\W\d_]*)*", w) for w in words)
