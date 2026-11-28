import { Bell, CheckCircle2, KeyRound, Plus, RefreshCw, Trash2 } from "lucide-react";
import { useState } from "react";
import { api } from "../lib/api";
import type { AlertWebhook, ExchangeAccount, SupportedExchange } from "../types/trading";

interface ExchangeVaultViewProps {
  supportedExchanges: SupportedExchange[];
  accounts: ExchangeAccount[];
  webhooks: AlertWebhook[];
  onRefresh: () => void;
}

export function ExchangeVaultView({
  supportedExchanges,
  accounts,
  webhooks,
  onRefresh,
}: ExchangeVaultViewProps) {
  const [label, setLabel] = useState("Binance Testnet Account");
  const [exchangeId, setExchangeId] = useState(supportedExchanges[0]?.id ?? "binance");
  const [apiKey, setApiKey] = useState("");
  const [apiSecret, setApiSecret] = useState("");
  const [passphrase, setPassphrase] = useState("");
  const [isTestnet, setIsTestnet] = useState(true);
  const [savingKey, setSavingKey] = useState(false);
  const [verifyFeedback, setVerifyFeedback] = useState<string>("");

  // Webhook form
  const [whName, setWhName] = useState("Telegram Trade Alerts");
  const [whChannel, setWhChannel] = useState<"telegram" | "discord" | "webhook">("telegram");
  const [whTarget, setWhTarget] = useState("");
  const [whChatId, setWhChatId] = useState("");

  const currentSpec = supportedExchanges.find((e) => e.id === exchangeId);

  const handleAddAccount = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavingKey(true);
    setVerifyFeedback("");
    try {
      await api.createExchangeAccount({
        label,
        exchange_id: exchangeId,
        api_key: apiKey,
        api_secret: apiSecret,
        passphrase,
        is_testnet: isTestnet,
      });
      setApiKey("");
      setApiSecret("");
      setPassphrase("");
      setVerifyFeedback("Encrypted API credentials stored securely in AES Vault.");
      onRefresh();
    } catch (err) {
      setVerifyFeedback((err as Error).message);
    } finally {
      setSavingKey(false);
    }
  };

  const handleVerify = async (id: string) => {
    setVerifyFeedback("Testing CCXT connection...");
    try {
      const res = await api.verifyExchangeAccount(id);
      if (res.verified) {
        const assets = Object.keys(res.balances ?? {}).slice(0, 6).join(", ");
        setVerifyFeedback(`Connected OK! Non-zero balances: ${assets || "0 assets"}`);
      } else {
        setVerifyFeedback(`Verification failed: ${res.error}`);
      }
      onRefresh();
    } catch (err) {
      setVerifyFeedback((err as Error).message);
    }
  };

  const handleAddWebhook = async (e: React.FormEvent) => {
    e.preventDefault();
    await api.createWebhook({
      name: whName,
      channel: whChannel,
      target: whTarget,
      chat_id: whChatId,
      notify_executions: true,
      notify_risk: true,
    });
    setWhTarget("");
    setWhChatId("");
    onRefresh();
  };

  const handleTestPing = async () => {
    const res = await api.testWebhooks();
    setVerifyFeedback(`Dispatched test ping to ${res.sent_count} active webhook(s).`);
  };

  return (
    <div className="grid grid-cols-1 xl:grid-cols-12 gap-4 h-full overflow-y-auto">
      {/* Left: Encrypted Exchange API Keys */}
      <div className="xl:col-span-7 bg-[#0b101b] border border-slate-800/90 rounded-xl p-4 flex flex-col gap-4">
        <div className="flex items-center justify-between border-b border-slate-800 pb-2.5">
          <div className="flex items-center gap-2">
            <KeyRound className="w-4 h-4 text-cyan-400" />
            <div>
              <h2 className="text-sm font-bold text-white">CCXT Encrypted Exchange Vault</h2>
              <p className="text-xs text-slate-400">
                API keys are Fernet AES-encrypted at rest; raw secrets are never returned over HTTP
              </p>
            </div>
          </div>
        </div>

        <form onSubmit={handleAddAccount} className="bg-[#070b12] border border-slate-800 rounded-xl p-3.5 space-y-3 text-xs">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
            <div>
              <label className="text-[10px] uppercase text-slate-400 block mb-1">Account Label</label>
              <input
                value={label}
                onChange={(e) => setLabel(e.target.value)}
                required
                className="w-full bg-[#0b101b] border border-slate-700 rounded-lg px-2.5 py-1.5 text-white"
              />
            </div>
            <div>
              <label className="text-[10px] uppercase text-slate-400 block mb-1">Exchange (CCXT)</label>
              <select
                value={exchangeId}
                onChange={(e) => setExchangeId(e.target.value)}
                className="w-full bg-[#0b101b] border border-slate-700 rounded-lg px-2.5 py-1.5 text-white"
              >
                {supportedExchanges.map((ex) => (
                  <option key={ex.id} value={ex.id}>
                    {ex.name} {ex.supports_testnet ? "(Testnet + Live)" : "(Live only)"}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
            <div>
              <label className="text-[10px] uppercase text-slate-400 block mb-1">API Key</label>
              <input
                type="password"
                value={apiKey}
                onChange={(e) => setApiKey(e.target.value)}
                required
                placeholder="Paste exchange API key"
                className="w-full bg-[#0b101b] border border-slate-700 rounded-lg px-2.5 py-1.5 font-mono-num text-white"
              />
            </div>
            <div>
              <label className="text-[10px] uppercase text-slate-400 block mb-1">API Secret</label>
              <input
                type="password"
                value={apiSecret}
                onChange={(e) => setApiSecret(e.target.value)}
                required
                placeholder="Paste exchange API secret"
                className="w-full bg-[#0b101b] border border-slate-700 rounded-lg px-2.5 py-1.5 font-mono-num text-white"
              />
            </div>
          </div>

          {currentSpec?.requires_passphrase && (
            <div>
              <label className="text-[10px] uppercase text-slate-400 block mb-1">API Passphrase</label>
              <input
                type="password"
                value={passphrase}
                onChange={(e) => setPassphrase(e.target.value)}
                placeholder="Required for OKX / KuCoin / Bitget"
                className="w-full bg-[#0b101b] border border-slate-700 rounded-lg px-2.5 py-1.5 font-mono-num text-white"
              />
            </div>
          )}

          <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
            <label className="flex items-center gap-2 text-slate-300 cursor-pointer">
              <input
                type="checkbox"
                checked={isTestnet}
                onChange={(e) => setIsTestnet(e.target.checked)}
                className="accent-amber-400"
              />
              Sandbox / Exchange Testnet Mode (recommended for testing real API execution)
            </label>

            <button
              type="submit"
              disabled={savingKey}
              className="px-4 py-1.5 rounded-lg bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-bold flex items-center gap-1.5 cursor-pointer"
            >
              <Plus className="w-3.5 h-3.5" />
              {savingKey ? "Encrypting..." : "Save to Vault"}
            </button>
          </div>
        </form>

        {verifyFeedback && (
          <div className="text-xs p-2.5 rounded-lg bg-slate-900 border border-cyan-500/30 text-cyan-200">
            {verifyFeedback}
          </div>
        )}

        {/* Saved Exchange Accounts */}
        <div className="space-y-2">
          <div className="text-xs font-bold text-slate-300">Connected Exchange Accounts ({accounts.length})</div>
          {accounts.length === 0 ? (
            <div className="text-xs text-slate-500 py-6 text-center border border-dashed border-slate-800 rounded-xl">
              No external exchange accounts stored yet. Add Binance/Bybit/OKX Testnet or Live keys above.
            </div>
          ) : (
            accounts.map((a) => (
              <div
                key={a.id}
                className="bg-[#070b12] border border-slate-800 rounded-xl p-3 flex flex-wrap items-center justify-between gap-3"
              >
                <div>
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-bold text-white">{a.label}</span>
                    <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-800 text-cyan-300 uppercase font-bold">
                      {a.exchange_id}
                    </span>
                    <span
                      className={`text-[10px] px-1.5 py-0.5 rounded font-bold uppercase ${
                        a.is_testnet
                          ? "bg-amber-500/20 text-amber-300"
                          : "bg-rose-500/20 text-rose-300"
                      }`}
                    >
                      {a.is_testnet ? "TESTNET" : "LIVE"}
                    </span>
                  </div>
                  <div className="text-[11px] font-mono-num text-slate-400 mt-1">
                    Key: {a.api_key_masked} · Status:{" "}
                    <span className="text-slate-200">{a.last_status}</span>
                  </div>
                </div>

                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => handleVerify(a.id)}
                    className="px-2.5 py-1 rounded-lg bg-cyan-500/15 hover:bg-cyan-500/25 border border-cyan-500/30 text-cyan-300 text-xs flex items-center gap-1 cursor-pointer"
                  >
                    <RefreshCw className="w-3 h-3" /> Verify & Fetch Balance
                  </button>
                  <button
                    type="button"
                    onClick={() => api.deleteExchangeAccount(a.id).then(onRefresh)}
                    className="p-1.5 rounded-lg bg-rose-500/10 hover:bg-rose-500/25 text-rose-400 cursor-pointer"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>
            ))
          )}
        </div>
      </div>

      {/* Right: Telegram / Discord / Webhook Alerts */}
      <div className="xl:col-span-5 bg-[#0b101b] border border-slate-800/90 rounded-xl p-4 flex flex-col gap-4">
        <div className="flex items-center justify-between border-b border-slate-800 pb-2.5">
          <div className="flex items-center gap-2">
            <Bell className="w-4 h-4 text-cyan-400" />
            <div>
              <h2 className="text-sm font-bold text-white">Real-Time Alert Channels</h2>
              <p className="text-xs text-slate-400">Telegram, Discord & HTTP Webhooks on fills & risk events</p>
            </div>
          </div>
          <button
            type="button"
            onClick={handleTestPing}
            className="px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 text-[11px] text-slate-200 cursor-pointer"
          >
            Test Ping
          </button>
        </div>

        <form onSubmit={handleAddWebhook} className="bg-[#070b12] border border-slate-800 rounded-xl p-3.5 space-y-2.5 text-xs">
          <div className="grid grid-cols-2 gap-2">
            <div>
              <label className="text-[10px] uppercase text-slate-400 block mb-1">Channel</label>
              <select
                value={whChannel}
                onChange={(e) => setWhChannel(e.target.value as "telegram" | "discord" | "webhook")}
                className="w-full bg-[#0b101b] border border-slate-700 rounded-lg px-2 py-1.5 text-white"
              >
                <option value="telegram">Telegram Bot</option>
                <option value="discord">Discord Webhook</option>
                <option value="webhook">Custom Webhook</option>
              </select>
            </div>
            <div>
              <label className="text-[10px] uppercase text-slate-400 block mb-1">Label</label>
              <input
                value={whName}
                onChange={(e) => setWhName(e.target.value)}
                required
                className="w-full bg-[#0b101b] border border-slate-700 rounded-lg px-2 py-1.5 text-white"
              />
            </div>
          </div>

          <div>
            <label className="text-[10px] uppercase text-slate-400 block mb-1">
              {whChannel === "telegram" ? "Telegram Bot Token" : "Webhook URL"}
            </label>
            <input
              type="password"
              value={whTarget}
              onChange={(e) => setWhTarget(e.target.value)}
              required
              placeholder={whChannel === "telegram" ? "123456:ABC-..." : "https://discord.com/api/webhooks/..."}
              className="w-full bg-[#0b101b] border border-slate-700 rounded-lg px-2.5 py-1.5 font-mono-num text-white"
            />
          </div>

          {whChannel === "telegram" && (
            <div>
              <label className="text-[10px] uppercase text-slate-400 block mb-1">Telegram Chat ID</label>
              <input
                value={whChatId}
                onChange={(e) => setWhChatId(e.target.value)}
                required
                placeholder="-100123456789"
                className="w-full bg-[#0b101b] border border-slate-700 rounded-lg px-2.5 py-1.5 font-mono-num text-white"
              />
            </div>
          )}

          <button
            type="submit"
            className="w-full py-2 rounded-lg bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-bold cursor-pointer"
          >
            Add Alert Channel
          </button>
        </form>

        <div className="space-y-2">
          {webhooks.map((w) => (
            <div
              key={w.id}
              className="bg-[#070b12] border border-slate-800 rounded-xl p-3 flex items-center justify-between"
            >
              <div>
                <div className="flex items-center gap-2">
                  <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />
                  <span className="text-xs font-bold text-white">{w.name}</span>
                  <span className="text-[10px] uppercase px-1.5 py-0.5 rounded bg-slate-800 text-slate-300">
                    {w.channel}
                  </span>
                </div>
                <div className="text-[11px] font-mono-num text-slate-400 mt-1">
                  {w.target_masked} {w.chat_id ? `· chat ${w.chat_id}` : ""}
                </div>
              </div>
              <button
                type="button"
                onClick={() => api.deleteWebhook(w.id).then(onRefresh)}
                className="p-1.5 rounded-lg bg-rose-500/10 hover:bg-rose-500/25 text-rose-400 cursor-pointer"
              >
                <Trash2 className="w-3.5 h-3.5" />
              </button>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
