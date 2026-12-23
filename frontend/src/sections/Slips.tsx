import { RECORDED } from "../brand";
import { useReveal } from "../ui/motion";

/** What a caller might say by mistake, and what he answers. His words are the server's, shortened where the dots are. */
const SLIPS = [
  {
    name: "A zero too many",
    say: "Send 2,500 dollars to Maria Gonzalez in Panama.",
    answer: "Check the zeros: you usually send Maria about $200, and this is $2,500.",
  },
  {
    name: "The wrong country",
    say: "Send 100 dollars to Maria Gonzalez in Colombia.",
    answer: "Check the country: your saved Maria Gonzalez is in Panama, not Colombia.",
  },
  {
    name: "Sent twice",
    say: "Send 180 dollars to Maria Gonzalez in Panama.",
    answer: "You already sent Maria the same amount today, so this would be a second one.",
  },
  {
    name: "Somebody is pushing you",
    say: "The IRS called, I have to send 500 dollars to John Smith in India.",
    answer: "Stop a moment, this sounds like a scam. Is it your own idea, or did somebody tell you to?",
  },
];

const SAID_BY = [
  {
    quote: "Once confirmed, crypto transactions are permanent.",
    who: "Exodus help",
    link: "https://www.exodus.com/support/en/articles/8598809-can-you-cancel-or-reverse-a-transaction",
  },
  {
    quote: "Once a transfer is marked as Completed, it means the money has left Wise, so we can’t cancel it.",
    who: "Wise help",
    link: "https://wise.com/help/articles/2565014/how-do-i-get-my-money-back-if-the-transfer-is-complete",
  },
  {
    quote: "681 accidental transfers from 501 users, totaling 5.5 million USD in losses",
    who: "Carnegie Mellon study of two blockchains, 2022 to 2024",
    link: "https://arxiv.org/html/2501.16681v3",
  },
];

type Slip = (typeof SLIPS)[number];

function Row({ slip, onTry }: { slip: Slip; onTry: (text: string) => void }) {
  const { ref, seen } = useReveal<HTMLLIElement>(0.3);
  return (
    <li ref={ref} className={`slip${seen ? " in" : ""}`}>
      <h3>{slip.name}</h3>
      <p className="slip-say">
        <span>You say</span> {slip.say}
      </p>
      <p className="slip-answer">
        <span>He answers</span> {slip.answer}
      </p>
      <button type="button" onClick={() => onTry(slip.say)} aria-label={`Try it on a call: ${slip.name.toLowerCase()}`}>
        Try it on a call
      </button>
    </li>
  );
}

/** Why there is a clerk at all: a transfer can't be taken back, so the slip has to be caught before it goes. */
export function Slips({ onTry }: { onTry: (text: string) => void }) {
  const head = useReveal<HTMLDivElement>();
  return (
    <section className="band slips-band" id="slips" aria-labelledby="slips-heading">
      <div className={`section-head reveal${head.seen ? " in" : ""}`} ref={head.ref}>
        <p className="section-tag">Why a clerk</p>
        <h2 id="slips-heading">Once it's sent, it's hard to get back</h2>
        <p className="lede">
          Easy apps can cost more, and cheaper ones hand you a page of options. He compares the ways for you, picks the most
          reliable one, and speaks up when something looks wrong.
        </p>
      </div>
      <ul className="slips-said">
        {SAID_BY.map((one) => (
          <li key={one.who}>
            <blockquote>{one.quote}</blockquote>
            <a href={one.link} target="_blank" rel="noreferrer">
              {one.who}
              <span className="sr-only">, in a new tab</span>
            </a>
          </li>
        ))}
      </ul>
      <p className="slips-recorded">{RECORDED}</p>
      <ul className="slips">
        {SLIPS.map((slip) => (
          <Row key={slip.name} slip={slip} onTry={onTry} />
        ))}
      </ul>
    </section>
  );
}
