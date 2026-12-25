import btc from "./art/btc.webp?no-inline";
import btcSmall from "./art/btc-small.webp?no-inline";
import btcModel from "./art/btc.glb?url";
import eth from "./art/eth.webp?no-inline";
import ethSmall from "./art/eth-small.webp?no-inline";
import ethModel from "./art/eth.glb?url";
import usd from "./art/usd.webp?no-inline";
import usdSmall from "./art/usd-small.webp?no-inline";
import usdModel from "./art/usd.glb?url";
import usdc from "./art/usdc.webp?no-inline";
import usdcSmall from "./art/usdc-small.webp?no-inline";
import usdcModel from "./art/usdc.glb?url";
import usdt from "./art/usdt.webp?no-inline";
import usdtSmall from "./art/usdt-small.webp?no-inline";
import usdtModel from "./art/usdt.glb?url";

/** Made by tools/coins. Addresses only (no-inline): nothing here is fetched before a coin is on the page. */
export const ART: Partial<Record<string, { still: string; small: string; model: string }>> = {
  USD: { still: usd, small: usdSmall, model: usdModel },
  USDT: { still: usdt, small: usdtSmall, model: usdtModel },
  USDC: { still: usdc, small: usdcSmall, model: usdcModel },
  BTC: { still: btc, small: btcSmall, model: btcModel },
  ETH: { still: eth, small: ethSmall, model: ethModel },
};
