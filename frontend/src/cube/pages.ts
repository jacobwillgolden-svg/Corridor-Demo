import { rng } from '../hero/paper';

/**
 * The pages printed on the blocks: six from "Bitcoin: A Peer-to-Peer Electronic Cash System" by Satoshi Nakamoto
 * (bitcoin.org/bitcoin.pdf). The words are the paper's own; its diagrams are redrawn to be readable this small.
 */
const SIZE = 768, LEFT = 20, RIGHT = SIZE - 20, INK = '#141626';
type Ctx = CanvasRenderingContext2D;
type At = [number, number];

function box(ctx: Ctx, x: number, y: number, w: number, h: number, label = '', dashed = false) {
  ctx.setLineDash(dashed ? [7, 5] : []);
  ctx.strokeRect(x, y, w, h);
  ctx.setLineDash([]);
  const lines = label ? label.split('\n') : [];
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  lines.forEach((line, i) => ctx.fillText(line, x + w / 2, y + h / 2 + 1 + (i - (lines.length - 1) / 2) * 23, w - 6));
  ctx.textAlign = 'left';
  ctx.textBaseline = 'alphabetic';
}

function arrow(ctx: Ctx, points: At[], dashed = false, head = true) {
  const [bx, by] = points[points.length - 1], [ax, ay] = points[points.length - 2];
  const way = Math.atan2(by - ay, bx - ax), size = head ? 15 : 0;
  ctx.setLineDash(dashed ? [7, 5] : []);
  ctx.beginPath();
  points.slice(0, -1).forEach(([x, y]) => ctx.lineTo(x, y));
  ctx.lineTo(bx - Math.cos(way) * size, by - Math.sin(way) * size);
  ctx.stroke();
  ctx.setLineDash([]);
  if (!head) return;
  ctx.beginPath();
  ctx.moveTo(bx, by);
  for (const side of [-.42, .42]) ctx.lineTo(bx - Math.cos(way + side) * 18, by - Math.sin(way + side) * 18);
  ctx.fill();
}

function slanted(ctx: Ctx, text: string, x: number, y: number, angle: number) {
  ctx.save();
  ctx.translate(x, y);
  ctx.rotate(angle);
  ctx.textAlign = 'center';
  const width = ctx.measureText(text).width + 8;
  ctx.fillStyle = '#fffefa';
  ctx.fillRect(-width / 2, -11, width, 22);
  ctx.fillStyle = INK;
  ctx.fillText(text, 0, 7);
  ctx.restore();
}

/** Each payment is signed over to the next owner. */
function signatures(ctx: Ctx) {
  const x = (i: number) => 32 + i * 244;
  for (let i = 0; i < 3; i++) {
    const at = x(i);
    box(ctx, at, 82, 216, 300);
    ctx.fillText('Transaction', at + 14, 108);
    box(ctx, at + 20, 122, 176, 60, `Owner ${i + 1}'s\nPublic Key`);
    box(ctx, at + 44, 226, 76, 38, 'Hash');
    box(ctx, at + 28, 306, 136, 60, `Owner ${i}'s\nSignature`);
    box(ctx, at + 20, 420, 176, 60, `Owner ${i + 1}'s\nPrivate Key`);
    arrow(ctx, [[at + 100, 182], [at + 100, 226]]);
    arrow(ctx, [[at + 82, 264], [at + 82, 306]]);
    arrow(ctx, [[i ? at - 28 : 12, 204], [at + 62, 204], [at + 62, 226]]);
  }
  for (let i = 0; i < 2; i++) {
    const at = x(i), next = x(i + 1) + 28;
    arrow(ctx, [[at + 180, 182], [at + 180, 258], [next, 322]], true);
    arrow(ctx, [[at + 196, 436], [next, 352]], true);
    slanted(ctx, 'Verify', at + 222, 287, .7);
    slanted(ctx, 'Sign', at + 232, 396, -.84);
  }
}

/** Each block holds the hash of the one before it. */
function work(ctx: Ctx) {
  for (let i = 0; i < 2; i++) {
    const at = 62 + i * 350;
    box(ctx, at, 96, 296, 236);
    ctx.fillText('Block', at + 16, 128);
    box(ctx, at + 20, 150, 144, 62, 'Prev Hash');
    box(ctx, at + 180, 150, 96, 62, 'Nonce');
    for (let n = 0; n < 3; n++) box(ctx, at + 20 + n * 90, 242, 76, 62, n < 2 ? 'Tx' : '...');
    arrow(ctx, [[i ? at - 54 : 12, 181], [at + 20, 181]]);
  }
  arrow(ctx, [[708, 181], [756, 181]]);
}

/** A block's payments under one hash, and the same block with the spent ones cut away. */
function merkle(ctx: Ctx) {
  for (const [at, pruned] of [[20, false], [392, true]] as [number, boolean][]) {
    box(ctx, at, 82, 356, 376);
    ctx.fillText('Block', at + 12, 108);
    box(ctx, at + 76, 92, 268, 132);
    ctx.fillText('Block Header', at + 90, 118);
    box(ctx, at + 88, 130, 120, 36, 'Prev Hash');
    box(ctx, at + 222, 130, 108, 36, 'Nonce');
    box(ctx, at + 120, 178, 124, 36, 'Root Hash');
    box(ctx, at + 44, 262, 92, 36, 'Hash01', !pruned);
    box(ctx, at + 220, 262, 92, 36, 'Hash23', true);
    arrow(ctx, [[at + 90, 262], [at + 148, 214]]);
    arrow(ctx, [[at + 266, 262], [at + 216, 214]]);
    for (let i = 0; i < 4; i++) {
      if (pruned && i < 2) continue;
      const x = at + 8 + i * 87, middle = x + 39;
      box(ctx, x, 336, 78, 36, 'Hash' + i, !(pruned && i === 2));
      arrow(ctx, [[middle, 336], [at + (i < 2 ? 90 : 266) + (i % 2 ? 20 : -20), 298]]);
      if (pruned && i === 2) continue;
      box(ctx, x + 6, 410, 66, 36, 'Tx' + i);
      arrow(ctx, [[middle, 410], [middle, 372]]);
    }
  }
  ctx.textAlign = 'center';
  ctx.fillText('Hashed in a Merkle Tree', 198, 486);
  ctx.fillText('After Pruning Tx0-2', 570, 486);
  ctx.textAlign = 'left';
}

/** One payment checked against the headers alone. */
function proof(ctx: Ctx) {
  ctx.fillText('Longest Proof-of-Work Chain', LEFT, 92);
  for (let i = 0; i < 3; i++) {
    const at = 36 + i * 242;
    box(ctx, at, 108, 212, 144);
    ctx.fillText('Block Header', at + 12, 136);
    box(ctx, at + 10, 150, 110, 38, 'Prev Hash');
    box(ctx, at + 130, 150, 72, 38, 'Nonce');
    box(ctx, at + 36, 202, 136, 38, 'Merkle Root');
    arrow(ctx, [[i ? at - 30 : 8, 169], [at + 10, 169]]);
  }
  arrow(ctx, [[732, 169], [762, 169]]);
  box(ctx, 240, 300, 104, 38, 'Hash01');
  box(ctx, 424, 300, 104, 38, 'Hash23', true);
  box(ctx, 366, 378, 92, 38, 'Hash2');
  box(ctx, 494, 378, 92, 38, 'Hash3', true);
  box(ctx, 505, 452, 70, 38, 'Tx3');
  arrow(ctx, [[292, 300], [352, 240]]);
  arrow(ctx, [[476, 300], [416, 240]]);
  arrow(ctx, [[412, 378], [456, 338]]);
  arrow(ctx, [[540, 378], [496, 338]]);
  arrow(ctx, [[540, 452], [540, 416]]);
  ctx.fillText('Merkle Branch', 598, 346, 150);
  ctx.fillText('for Tx3', 598, 372);
}

/** Where the wall stands between who you are and what you paid. */
function privacy(ctx: Ctx) {
  ctx.fillText('Traditional Privacy Model', LEFT, 100);
  box(ctx, 20, 138, 112, 50, 'Identities');
  box(ctx, 156, 138, 134, 50, 'Transactions');
  box(ctx, 326, 122, 124, 82, 'Trusted\nThird Party');
  box(ctx, 486, 122, 136, 82, 'Counterparty');
  box(ctx, 660, 122, 88, 82, 'Public');
  arrow(ctx, [[132, 163], [156, 163]], false, false);
  arrow(ctx, [[290, 163], [326, 163]]);
  arrow(ctx, [[450, 163], [486, 163]]);
  arrow(ctx, [[641, 106], [641, 222]], false, false);
  ctx.fillText('New Privacy Model', LEFT, 300);
  box(ctx, 20, 346, 130, 58, 'Identities');
  box(ctx, 214, 346, 160, 58, 'Transactions');
  box(ctx, 440, 326, 150, 98, 'Public');
  arrow(ctx, [[182, 320], [182, 430]], false, false);
  arrow(ctx, [[374, 375], [440, 375]]);
}

/** The paper's front page. */
function front(ctx: Ctx) {
  ctx.textAlign = 'center';
  ctx.font = 'bold 40px Georgia';
  ctx.fillText('Bitcoin: A Peer-to-Peer', SIZE / 2, 70);
  ctx.fillText('Electronic Cash System', SIZE / 2, 118);
  ctx.font = '600 25px Georgia';
  ctx.fillText('Satoshi Nakamoto', SIZE / 2, 172);
  ctx.textAlign = 'left';
}

const SHEETS: { title?: string; draw(ctx: Ctx): void; from: number; text: string }[] = [
  {
    draw: front, from: 214,
    text: "Abstract. A purely peer-to-peer version of electronic cash would allow online payments to be sent directly from one party to another without going through a financial institution. Digital signatures provide part of the solution, but the main benefits are lost if a trusted third party is still required to prevent double-spending. We propose a solution to the double-spending problem using a peer-to-peer network. The network timestamps transactions by hashing them into an ongoing chain of hash-based proof-of-work, forming a record that cannot be changed without redoing the proof-of-work. The longest chain not only serves as proof of the sequence of events witnessed, but proof that it came from the largest pool of CPU power. As long as a majority of CPU power is controlled by nodes that are not cooperating to attack the network, they'll generate the longest chain and outpace attackers.",
  },
  {
    title: '2.  Transactions', draw: signatures, from: 520,
    text: "We define an electronic coin as a chain of digital signatures. Each owner transfers the coin to the next by digitally signing a hash of the previous transaction and the public key of the next owner and adding these to the end of the coin. A payee can verify the signatures to verify the chain of ownership. The problem of course is the payee can't verify that one of the owners did not double-spend the coin.",
  },
  {
    title: '4.  Proof-of-Work', draw: work, from: 380,
    text: "For our timestamp network, we implement the proof-of-work by incrementing a nonce in the block until a value is found that gives the block's hash the required zero bits. Once the CPU effort has been expended to make it satisfy the proof-of-work, the block cannot be changed without redoing the work. As later blocks are chained after it, the work to change the block would include redoing all the blocks after it. The proof-of-work also solves the problem of determining representation in majority decision making. If the majority were based on one-IP-address-one-vote, it could be subverted by anyone able to allocate many IPs.",
  },
  {
    title: '7.  Reclaiming Disk Space', draw: merkle, from: 526,
    text: "Once the latest transaction in a coin is buried under enough blocks, the spent transactions before it can be discarded to save disk space. To facilitate this without breaking the block's hash, transactions are hashed in a Merkle Tree [7][2][5], with only the root included in the block's hash. Old blocks can then be compacted by stubbing off branches of the tree. The interior hashes do not need to be stored.",
  },
  {
    title: '8.  Simplified Payment Verification', draw: proof, from: 528,
    text: "It is possible to verify payments without running a full network node. A user only needs to keep a copy of the block headers of the longest proof-of-work chain, which he can get by querying network nodes until he's convinced he has the longest chain, and obtain the Merkle branch linking the transaction to the block it's timestamped in.",
  },
  {
    title: '10.  Privacy', draw: privacy, from: 472,
    text: "The traditional banking model achieves a level of privacy by limiting access to information to the parties involved and the trusted third party. The necessity to announce all transactions publicly precludes this method, but privacy can still be maintained by breaking the flow of information in another place: by keeping public keys anonymous. The public can see that someone is sending an amount to someone else, but without information linking the transaction to anyone.",
  },
];
export const PAGES = SHEETS.length;
export const ACROSS = 3, DOWN = Math.ceil(PAGES / ACROSS);

let drawn: HTMLCanvasElement | undefined;
/** All the pages on one canvas, three to a row. Drawn once for the three scenes that use them. */
export function drawPages() {
  if (drawn) return drawn;
  const canvas = document.createElement('canvas');
  canvas.width = SIZE * ACROSS;
  canvas.height = SIZE * DOWN;
  const ctx = canvas.getContext('2d')!;
  SHEETS.forEach((sheet, n) => {
    const random = rng(n + 1);
    ctx.save();
    ctx.translate(n % ACROSS * SIZE, Math.floor(n / ACROSS) * SIZE);
    ctx.beginPath();
    ctx.rect(0, 0, SIZE, SIZE);
    ctx.clip();
    ctx.fillStyle = '#fffefa';
    ctx.fillRect(0, 0, SIZE, SIZE);
    ctx.fillStyle = ctx.strokeStyle = INK;
    if (sheet.title) {
      ctx.font = 'bold 31px Georgia';
      ctx.fillText(sheet.title, LEFT, 44);
    }
    // Heavy enough to survive being drawn small.
    ctx.lineWidth = 3;
    ctx.font = 'bold 21px Arial, sans-serif';
    sheet.draw(ctx);
    ctx.font = '600 22px Georgia';
    let line = '', y = sheet.from + 14;
    for (const word of sheet.text.split(' ')) {
      if (line && ctx.measureText(line + ' ' + word).width > RIGHT - LEFT) {
        ctx.fillText(line, LEFT, y);
        y += 28;
        line = word;
      } else line = line ? line + ' ' + word : word;
    }
    ctx.fillText(line, LEFT, y);
    // The grain of the paper.
    for (let i = 0; i < 12000; i++) {
      ctx.fillStyle = random() > .5 ? '#ffffff80' : '#5f544822';
      ctx.fillRect(random() * SIZE, random() * SIZE, 1 + random() * 4, 1 + random() * 2);
    }
    ctx.restore();
  });
  drawn = canvas;
  return canvas;
}
