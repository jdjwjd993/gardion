#!/usr/bin/env python3
# MIT License
# Garcia System Bot — Pro Clean (Tickets reworked)
# Features:
# • Welcome-Panel (clean)
# • Verify-Panel (Regeln + Banner + Button)
# • Tickets: Support-Center Panel, Modal-Erstellung, Status, Claim/Unclaim, Lock/Unlock,
#            Add/Remove, Rename, Transcript, Close mit Grund, Logs, Templates
# • Team-/Rollen-Tools (beitritt/kick/uprank/derank)
# • Teamliste (Auto-Refresh)
# • Giveaway: /giveaway start|end|reroll (🎉 robust; Defer + frische Message)
# • /info (Status + Featureliste)
#
# Requirements:
#   pip install -U "discord.py>=2.3.2" aiohttp

from __future__ import annotations
import os, io, json, asyncio, logging, re, time, sys, random
from typing import Optional, List, Dict, Tuple

# =========================
# ENV-VARS (KURZÜBERSICHT)
# =========================
# DISCORD_TOKEN, APPLICATION_ID, GUILD_ID
# PROJECT_NAME, TEAMLIST_FOOTER
# WELCOME_CHANNEL_ID, WELCOME_RULES_CHANNEL_ID, WELCOME_TICKET_CHANNEL_ID, WELCOME_BANNER_URL
# VERIFY_ROLE_ID, VERIFY_BANNER_URL
# TEAM_ACTIONS_CHANNEL_ID
# TICKET_PANEL_CHANNEL_ID, TICKET_PANEL_AUTOPOST, TICKET_CATEGORY_ID, TICKET_STAFF_ROLE_ID,
# TICKET_LOG_CHANNEL_ID, TICKET_PANEL_IMAGE_URL, TICKET_CATEGORIES, FRAC_PING_ROLE_ID,
# TICKET_MAX_OPEN_PER_USER, TICKET_COOLDOWN_SECONDS
# TEAMLIST_CHANNEL_ID, TEAMLIST_MESSAGE_ID, TEAMLIST_SECTIONS, TEAMLIST_REFRESH_SECONDS
# ENABLE_WEB, PORT

# -------- .env loader --------
def load_dotenv_file(path: str = ".env"):
    if not os.path.exists(path): return
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            s = line.strip()
            if not s or s.startswith("#") or "=" not in s: continue
            k, v = s.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())
load_dotenv_file()

# -------- helpers for env --------
def env_int(name: str, default: int = 0) -> int:
    v = (os.getenv(name, "") or "").strip()
    try: return int(v)
    except Exception: return default

def env_bool(name: str, default: bool = False) -> bool:
    return (os.getenv(name, "1" if default else "0").strip() == "1")

# -------- Logging --------
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
logging.basicConfig(level=getattr(logging, LOG_LEVEL, logging.INFO),
                    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s")
log = logging.getLogger("gracia-bot")

# -------- Design --------
COLOR_BG       = 0x2B2D31
COLOR_BRAND    = 0x5865F2
COLOR_SUCCESS  = 0x2ECC71
COLOR_WARN     = 0xF1C40F
COLOR_DANGER   = 0xE74C3C
BULLET         = "•"

# -------- Config --------
TOKEN = os.getenv("DISCORD_TOKEN")
if not TOKEN:
    raise SystemExit("DISCORD_TOKEN env is required.")

APPLICATION_ID = env_int("APPLICATION_ID", 0)
GUILD_ID       = env_int("GUILD_ID", 0)

PROJECT_NAME    = os.getenv("PROJECT_NAME", "Garcia City")
TEAMLIST_FOOTER = os.getenv("TEAMLIST_FOOTER", "© 2025 | Garcia Roleplay | Germany")

# Welcome
WELCOME_CHANNEL_ID        = env_int("WELCOME_CHANNEL_ID", 0)
WELCOME_RULES_CHANNEL_ID  = env_int("WELCOME_RULES_CHANNEL_ID", 0)
WELCOME_TICKET_CHANNEL_ID = env_int("WELCOME_TICKET_CHANNEL_ID", 0)
WELCOME_BANNER_URL        = os.getenv("WELCOME_BANNER_URL", "")

# Verify
VERIFY_ROLE_ID    = env_int("VERIFY_ROLE_ID", 0)
VERIFY_BANNER_URL = os.getenv("VERIFY_BANNER_URL", "")

# Team-Log
TEAM_ACTIONS_CHANNEL_ID = env_int("TEAM_ACTIONS_CHANNEL_ID", 0)

# Tickets
TICKET_PANEL_CHANNEL_ID = env_int("TICKET_PANEL_CHANNEL_ID", 0)
TICKET_PANEL_AUTOPOST   = env_bool("TICKET_PANEL_AUTOPOST", True)
TICKET_CATEGORY_ID      = env_int("TICKET_CATEGORY_ID", 0)
TICKET_STAFF_ROLE_ID    = env_int("TICKET_STAFF_ROLE_ID", 0)
TICKET_LOG_CHANNEL_ID   = env_int("TICKET_LOG_CHANNEL_ID", 0)
TICKET_PANEL_IMAGE_URL  = os.getenv("TICKET_PANEL_IMAGE_URL", "")
TICKET_CATEGORIES       = os.getenv("TICKET_CATEGORIES", "")
FRAC_PING_ROLE_ID       = env_int("FRAC_PING_ROLE_ID", 0)
TICKET_MAX_OPEN_PER_USER = env_int("TICKET_MAX_OPEN_PER_USER", 1)
TICKET_COOLDOWN_SECONDS  = env_int("TICKET_COOLDOWN_SECONDS", 300)

# Teamliste
TEAMLIST_CHANNEL_ID      = env_int("TEAMLIST_CHANNEL_ID", 0)
TEAMLIST_MESSAGE_ID      = env_int("TEAMLIST_MESSAGE_ID", 0)
TEAMLIST_SECTIONS_JSON   = os.getenv("TEAMLIST_SECTIONS", "")
TEAMLIST_REFRESH_SECONDS = env_int("TEAMLIST_REFRESH_SECONDS", 900)

# Mini web
ENABLE_WEB = env_bool("ENABLE_WEB", False)
PORT       = env_int("PORT", 8080)

# -------- Discord imports --------
import discord
from discord import app_commands
from discord.ext import commands, tasks

intents = discord.Intents.default()
intents.guilds = True
intents.members = True  # empfohlen

bot_kwargs = dict(command_prefix=commands.when_mentioned, intents=intents)
if APPLICATION_ID > 0:
    bot_kwargs["application_id"] = APPLICATION_ID
bot = commands.Bot(**bot_kwargs)

START_TIME = time.time()

# -------- In-Memory State --------
_ticket_counters: Dict[str, int] = {}
_ticket_claims: Dict[int, int] = {}       # channel_id -> claimer_id
_user_last_open: Dict[int, float] = {}    # cooldown
_user_open_channels: Dict[int, set] = {}  # user_id -> set(channel_id)

def next_ticket_number(prefix: str) -> int:
    _ticket_counters[prefix] = _ticket_counters.get(prefix, 0) + 1
    return _ticket_counters[prefix]

def set_user_open(user_id: int, channel_id: int, add: bool):
    s = _user_open_channels.get(user_id)
    if s is None:
        s = set(); _user_open_channels[user_id] = s
    if add: s.add(channel_id)
    else:   s.discard(channel_id)

def count_user_open(user_id: int) -> int:
    return len(_user_open_channels.get(user_id, set()))

def cooldown_left(user_id: int) -> int:
    last = _user_last_open.get(user_id, 0.0)
    left = int(last + TICKET_COOLDOWN_SECONDS - time.time())
    return left if left > 0 else 0

def mark_open_now(user_id: int):
    _user_last_open[user_id] = time.time()

# -------- Helpers --------
DUR_PATTERN = re.compile(r"(?i)\b(\d+)\s*([smhd])\b")  # 10m, 2h, 1d, 45s

def parse_duration_to_seconds(text: str) -> int:
    total = 0
    for num, unit in DUR_PATTERN.findall(text or ""):
        n = int(num); u = unit.lower()
        total += n * (1 if u=="s" else 60 if u=="m" else 3600 if u=="h" else 86400)
    return total

def _soft_code(text: str) -> str: return f"`{text}`"
def _chan_mention(cid: int) -> str: return f"<#{cid}>" if cid else _soft_code("#kanal-fehlt")

def _get_text_channel(guild: discord.Guild, channel_id: int) -> Optional[discord.TextChannel]:
    ch = guild.get_channel(channel_id) if channel_id else None
    return ch if isinstance(ch, discord.TextChannel) else None

async def ensure_log_channel(guild: discord.Guild) -> Optional[discord.TextChannel]:
    ch = guild.get_channel(TICKET_LOG_CHANNEL_ID) if TICKET_LOG_CHANNEL_ID else None
    return ch if isinstance(ch, discord.TextChannel) else None

async def make_transcript(channel: discord.TextChannel) -> discord.File:
    msgs = [m async for m in channel.history(limit=500, oldest_first=True)]
    lines = []
    for m in msgs:
        ts = m.created_at.isoformat()
        content = m.content
        if m.attachments:
            content += " " + " ".join(a.url for a in m.attachments)
        lines.append(f"[{ts}] {m.author}<{m.author.id}>: {content}")
    buf = io.BytesIO("\n".join(lines).encode("utf-8"))
    return discord.File(buf, filename=f"transcript_{channel.name}.txt")

async def find_bot_embed_message(channel: discord.TextChannel, title: str) -> Optional[discord.Message]:
    if not isinstance(channel, discord.TextChannel): return None
    async for m in channel.history(limit=300):
        if m.author == channel.guild.me and m.embeds:
            e = m.embeds[0]
            if (e.title or "").strip() == title.strip():
                return m
    return None

def get_embed_field(embed: discord.Embed, name: str) -> Optional[str]:
    for f in embed.fields:
        if (f.name or "").strip().lower() == name.strip().lower():
            return f.value
    return None

# -------- Verify Views & Embeds --------
class VerifyView(discord.ui.View):
    def __init__(self): super().__init__(timeout=None)

    @discord.ui.button(label="Verifizieren", style=discord.ButtonStyle.success, custom_id="verify_button")
    async def verify(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not VERIFY_ROLE_ID:
            return await interaction.response.send_message("Verifizierung ist deaktiviert (VERIFY_ROLE_ID=0).", ephemeral=True)
        guild = interaction.guild
        role = guild.get_role(VERIFY_ROLE_ID) if guild else None
        if not role:
            return await interaction.response.send_message("Verify-Rolle nicht gefunden.", ephemeral=True)
        member = guild.get_member(interaction.user.id) or await guild.fetch_member(interaction.user.id)
        try:
            await member.add_roles(role, reason="Verify button")
            await interaction.response.send_message("✅ Verifiziert! Willkommen im Server.", ephemeral=True)
        except discord.Forbidden:
            await interaction.response.send_message("Fehlende Rechte (Rollen-Hierarchie / Manage Roles).", ephemeral=True)

def build_verify_rules_embed() -> discord.Embed:
    rules_link  = _chan_mention(WELCOME_RULES_CHANNEL_ID) or _soft_code("#discord-regeln")
    intro = f"Mit Klick auf **Verifizieren** bestätigst du das Regelwerk und erhältst Zugriff auf alle Kanäle.\nBitte lies die Regeln in {rules_link}."
    bullets = [
        "Sei respektvoll – kein Mobbing, keine Beleidigungen.",
        "Keine Diskriminierung, kein Spam.",
        "Anweisungen des Teams ist Folge zu leisten.",
        "Kritik sachlich & konstruktiv.",
        "Keine NSFW/anstößigen Inhalte oder Fremdwerbung.",
        "Keine personenbezogenen Daten ohne Zustimmung."
    ]
    desc = f"{intro}\n\n" + "\n".join([f"{BULLET} {b}" for b in bullets])
    e = discord.Embed(title=f"📜 {PROJECT_NAME} • Regelwerk", description=desc, color=COLOR_BG)
    if VERIFY_BANNER_URL: e.set_image(url=VERIFY_BANNER_URL)
    e.set_footer(text=f"{PROJECT_NAME} • Bitte verifiziere dich, um zu starten")
    return e

# -------- Tickets – Daten & Parser --------
def parse_categories() -> List[Dict]:
    default = [
        {"label":"Allgemeine Hilfe","desc":"Fragen & allgemeiner Support.","emoji":"📋","prefix":"hilfe"},
        {"label":"Technischer Support","desc":"Fehler & Probleme.","emoji":"🛠️","prefix":"support"},
        {"label":"Team-Bewerbung","desc":"Bewirb dich fürs Team.","emoji":"📝","prefix":"bewerbung"},
        {"label":"Nutzer melden","desc":"Regelverstöße.","emoji":"🚩","prefix":"report"},
        {"label":"Fraktionsanliegen","desc":"Anliegen/Absprachen für Fraktionen.","emoji":"🛡️","prefix":"fraktion",
         "ping_role_id": FRAC_PING_ROLE_ID if FRAC_PING_ROLE_ID > 0 else 0,
         "template": ["Welche Fraktion?","Kurzbeschreibung des Anliegens","Dringlichkeit (niedrig/mittel/hoch)"]}
    ]
    if not TICKET_CATEGORIES: return default
    try:
        data = json.loads(TICKET_CATEGORIES); out = []
        for c in data:
            out.append({
                "label":   str(c.get("label",""))[:100] or "Kategorie",
                "desc":    str(c.get("desc",""))[:200] or "",
                "emoji":   c.get("emoji"),
                "prefix":  (c.get("prefix") or c.get("label") or "ticket").lower()[:30],
                "ping_role_id": int(c.get("ping_role_id", 0)) if str(c.get("ping_role_id","")).isdigit() else 0,
                "template": list(c.get("template", [])) if isinstance(c.get("template", []), list) else []
            })
        return out
    except Exception as e:
        log.exception("Failed parsing TICKET_CATEGORIES: %s", e)
        return default

def is_ticket_staff(member: discord.Member) -> bool:
    if member.guild_permissions.manage_channels: return True
    return bool(TICKET_STAFF_ROLE_ID and any(r.id == TICKET_STAFF_ROLE_ID for r in member.roles))

def is_ticket_controller(inter: discord.Interaction) -> Tuple[bool, str]:
    member = inter.user
    if not is_ticket_staff(member):
        return False, "❌ Nur Team darf diese Aktion ausführen."
    claimer = _ticket_claims.get(inter.channel_id)
    if claimer and claimer != member.id and not member.guild_permissions.manage_channels:
        return False, "❌ Dieses Ticket ist von einem Teammitglied übernommen worden."
    return True, ""

# -------- Tickets – UI --------
def build_ticket_header_embed(cat_label: str, num: int, subject: str, creator: discord.Member, status: str = "Offen") -> discord.Embed:
    e = discord.Embed(
        title=f"🎫 Ticket #{num:04d} • {cat_label}",
        description="Ein Teammitglied meldet sich gleich. Nutze die Buttons unten, um das Ticket zu verwalten.",
        color=COLOR_BRAND
    )
    e.add_field(name="Thema", value=subject or "—", inline=False)
    e.add_field(name="Status", value=status, inline=True)
    e.add_field(name="Ersteller", value=creator.mention, inline=True)
    e.set_footer(text=TEAMLIST_FOOTER)
    return e

async def update_ticket_status_embed(channel: discord.TextChannel, *, status: Optional[str] = None, claimer: Optional[discord.Member] = None):
    msg = await find_ticket_header_message(channel, title_prefix:="🎫 Ticket")
    if not msg or not msg.embeds:
        # Fallback: suche letzte Bot-Nachricht mit 🎫
        async for m in channel.history(limit=50):
            if m.author == channel.guild.me and m.embeds and (m.embeds[0].title or "").startswith("🎫 Ticket"):
                msg = m; break
        if not msg: return
    old = msg.embeds[0]
    new = discord.Embed(title=old.title, description=old.description, color=old.color)
    # Felder rekonstruieren
    thema = get_embed_field(old, "Thema") or "—"
    cur_status = status or get_embed_field(old, "Status") or "Offen"
    ersteller = get_embed_field(old, "Ersteller") or "—"
    new.add_field(name="Thema", value=thema, inline=False)
    new.add_field(name="Status", value=cur_status, inline=True)
    new.add_field(name="Ersteller", value=ersteller, inline=True)
    if claimer:
        new.add_field(name="Bearbeiter", value=claimer.mention, inline=True)
    for img in (("image", getattr(old, "image", None)), ("thumbnail", getattr(old, "thumbnail", None))):
        try:
            url = getattr(img[1], "url", None)
            if url and img[0] == "image": new.set_image(url=url)
            elif url: new.set_thumbnail(url=url)
        except Exception: pass
    new.set_footer(text=TEAMLIST_FOOTER)
    try:
        await msg.edit(embed=new)
    except Exception:
        pass

def ticket_topic(owner_id: int, prefix: str, num: int) -> str:
    return f"Ticket von {owner_id} | cat={prefix} | #{num:04d}"

def parse_owner_from_topic(topic: str) -> Optional[int]:
    if not topic: return None
    m = re.search(r"Ticket von (\d+)", topic)
    return int(m.group(1)) if m else None

# ---- Create Modal ----
class TicketCreateModal(discord.ui.Modal):
    def __init__(self, chosen: Dict):
        super().__init__(title=f"Ticket erstellen – {chosen['label']}", timeout=None)
        self.chosen = chosen
        hints = self.chosen.get("template", [])
        hint_txt = "\n".join([f"{i+1}. {q}" for i, q in enumerate(hints)]) if hints else "Beschreibe kurz dein Anliegen."
        self.subject = discord.ui.TextInput(label="Thema", placeholder="Kurz & präzise (z. B. 'Whitelist Anfrage')", max_length=80)
        self.details = discord.ui.TextInput(label="Details", style=discord.TextStyle.long, required=False,
                                            placeholder=hint_txt, max_length=1000)
        self.add_item(self.subject); self.add_item(self.details)

    async def on_submit(self, interaction: discord.Interaction):
        await create_ticket(interaction, self.chosen, str(self.subject.value).strip(), str(self.details.value or "").strip())

# ---- Select + Panel ----
class TicketSelect(discord.ui.Select):
    def __init__(self, categories: List[Dict]):
        options = [
            discord.SelectOption(
                label=c["label"][:100],
                description=(c.get("desc") or "")[:100] or None,
                emoji=c.get("emoji"),
                value=c.get("prefix", c["label"])[:100]
            ) for c in categories
        ]
        super().__init__(placeholder="Wähle eine Kategorie …", options=options, custom_id="ticket_select")

    async def callback(self, interaction: discord.Interaction):
        guild = interaction.guild
        if not guild:
            return await interaction.response.send_message("Kein Server.", ephemeral=True)
        left = cooldown_left(interaction.user.id)
        if left > 0:
            return await interaction.response.send_message(f"⏳ Bitte warte noch **{left}s**, bevor du ein neues Ticket erstellst.", ephemeral=True)
        if count_user_open(interaction.user.id) >= max(1, TICKET_MAX_OPEN_PER_USER):
            return await interaction.response.send_message("❌ Du hast bereits die maximale Anzahl offener Tickets.", ephemeral=True)

        chosen = next((c for c in parse_categories() if c["prefix"] == self.values[0]), None)
        if not chosen:
            return await interaction.response.send_message("Kategorie nicht gefunden.", ephemeral=True)
        # Modal öffnen – dadurch kein 10062 Timeout
        return await interaction.response.send_modal(TicketCreateModal(chosen))

class TicketPanelView(discord.ui.View):
    def __init__(self, categories: List[Dict]):
        super().__init__(timeout=None)
        self.add_item(TicketSelect(categories))

def ticket_panel_embed() -> discord.Embed:
    cats = parse_categories()
    k_text = "\n".join([f"{c.get('emoji','•')} **{c['label']}** — {c.get('desc','')}" for c in cats])
    guide = (
        f"1) Kategorie unten wählen\n"
        f"2) **Thema & Details** im Formular ausfüllen\n"
        f"3) Ticket wird privat eröffnet – Team meldet sich"
    )
    e = discord.Embed(title="🎫 Support Center", color=COLOR_BRAND,
                      description="Willkommen beim Support! Wir helfen dir schnell und professionell.")
    e.add_field(name="So funktioniert’s", value=guide, inline=False)
    e.add_field(name="Kategorien", value=k_text[:1000] or "-", inline=False)
    if TICKET_PANEL_IMAGE_URL: e.set_image(url=TICKET_PANEL_IMAGE_URL)
    e.set_footer(text=TEAMLIST_FOOTER)
    return e

# ---- Ticket-Erstellung ----
async def create_ticket(inter: discord.Interaction, chosen: Dict, subject: str, details: str):
    guild = inter.guild
    category = guild.get_channel(TICKET_CATEGORY_ID) if TICKET_CATEGORY_ID else None
    staff = guild.get_role(TICKET_STAFF_ROLE_ID) if TICKET_STAFF_ROLE_ID else None

    overwrites = {
        guild.default_role: discord.PermissionOverwrite(view_channel=False),
        inter.user: discord.PermissionOverwrite(view_channel=True, send_messages=True, attach_files=True, read_message_history=True),
    }
    if staff:
        overwrites[staff] = discord.PermissionOverwrite(view_channel=True, send_messages=True, manage_messages=True, read_message_history=True)

    num = next_ticket_number(chosen["prefix"])
    ch_name = f"{chosen['prefix']}-{num:04d}"
    ch = await guild.create_text_channel(name=ch_name, category=category, overwrites=overwrites, reason="Ticket erstellt",
                                         topic=ticket_topic(inter.user.id, chosen["prefix"], num))

    set_user_open(inter.user.id, ch.id, True)
    mark_open_now(inter.user.id)

    # optional Ping-Rolle (z. B. Fraktion)
    ping_txt = ""
    if chosen.get("ping_role_id", 0):
        role = guild.get_role(int(chosen["ping_role_id"]))
        if role: ping_txt = role.mention

    # Header
    header = build_ticket_header_embed(chosen["label"], num, subject, inter.user, status="Offen")
    await ch.send(content=f"{inter.user.mention} {ping_txt}".strip(), embed=header, view=TicketControlsView())
    # Erste Infos
    if details:
        await ch.send(embed=discord.Embed(title="📝 Details", description=details, color=COLOR_BG))

    await inter.response.send_message(f"✅ Ticket erstellt: {ch.mention}", ephemeral=True)

# --- Rename Modal ---
class RenameModal(discord.ui.Modal, title="Ticket umbenennen"):
    new_title = discord.ui.TextInput(label="Neuer Titel (kurz, ohne #)", placeholder="z. B. 'Whitelist Anfrage'", max_length=50)
    def __init__(self, channel: discord.TextChannel): super().__init__(); self.channel = channel
    @staticmethod
    def _slugify(s: str) -> str:
        s = re.sub(r"[^a-z0-9\- _]", "", s.lower().strip())
        s = s.replace(" ", "-").replace("_", "-")
        s = re.sub(r"-{2,}", "-", s).strip("-")
        return s or "ticket"
    async def on_submit(self, interaction: discord.Interaction):
        ok, reason = is_ticket_controller(interaction)
        if not ok: return await interaction.response.send_message(reason, ephemeral=True)
        base = self.channel.name.split("-", 1)[0]
        m = re.match(r"^([a-z0-9]+)-(\d{4})", self.channel.name)
        if m: base = f"{m.group(1)}-{m.group(2)}"
        slug = self._slugify(str(self.new_title))
        new_name = f"{base}-{slug}"
        try:
            await self.channel.edit(name=new_name, reason=f"Rename by {interaction.user}")
            await interaction.response.send_message(f"✅ Kanal umbenannt zu `{new_name}`.", ephemeral=True)
        except discord.Forbidden:
            await interaction.response.send_message("❌ Keine Rechte zum Umbenennen.", ephemeral=True)

# Add/Remove Modals
class AddMemberModal(discord.ui.Modal, title="Mitglied hinzufügen"):
    user_input = discord.ui.TextInput(label="User ID oder @Erwähnung", placeholder="@Name oder 123456789012345678")
    def __init__(self, channel: discord.TextChannel): super().__init__(); self.channel = channel
    async def on_submit(self, interaction: discord.Interaction):
        ok, reason = is_ticket_controller(interaction)
        if not ok: return await interaction.response.send_message(reason, ephemeral=True)
        txt = str(self.user_input.value).strip()
        guild = interaction.guild; user = None
        ids = re.findall(r"\d{15,25}", txt) or ([txt] if txt.isdigit() else [])
        if ids:
            try: user = await guild.fetch_member(int(ids[0]))
            except Exception: user = None
        if not user: return await interaction.response.send_message("User nicht gefunden.", ephemeral=True)
        try:
            await self.channel.set_permissions(user, view_channel=True, send_messages=True, attach_files=True, read_message_history=True)
            await interaction.response.send_message(f"✅ {user.mention} zum Ticket hinzugefügt.", ephemeral=True)
            await self.channel.send(f"➕ {user.mention} wurde zum Ticket hinzugefügt.")
        except discord.Forbidden:
            await interaction.response.send_message("Keine Rechte, um Berechtigungen zu ändern.", ephemeral=True)

class RemoveMemberModal(discord.ui.Modal, title="Mitglied entfernen"):
    user_input = discord.ui.TextInput(label="User ID oder @Erwähnung", placeholder="@Name oder 123456789012345678")
    def __init__(self, channel: discord.TextChannel): super().__init__(); self.channel = channel
    async def on_submit(self, interaction: discord.Interaction):
        ok, reason = is_ticket_controller(interaction)
        if not ok: return await interaction.response.send_message(reason, ephemeral=True)
        ids = re.findall(r"\d{15,25}", str(self.user_input.value))
        member = None
        if ids:
            try: member = await interaction.guild.fetch_member(int(ids[0]))
            except Exception: member = None
        if not member: return await interaction.response.send_message("User nicht gefunden.", ephemeral=True)
        try:
            await self.channel.set_permissions(member, overwrite=None)
            await interaction.response.send_message(f"✅ {member.mention} aus dem Ticket entfernt.", ephemeral=True)
            await self.channel.send(f"➖ {member.mention} wurde aus dem Ticket entfernt.")
        except discord.Forbidden:
            await interaction.response.send_message("Keine Rechte, um Berechtigungen zu ändern.", ephemeral=True)

# Close Modal
class CloseModal(discord.ui.Modal, title="Ticket schließen"):
    reason_input = discord.ui.TextInput(label="Grund (optional)", style=discord.TextStyle.long, required=False, max_length=200)
    def __init__(self, channel: discord.TextChannel): super().__init__(); self.channel = channel
    async def on_submit(self, interaction: discord.Interaction):
        ok, reason = is_ticket_controller(interaction)
        if not ok: return await interaction.response.send_message(reason, ephemeral=True)
        await close_ticket(self.channel, interaction, str(self.reason_input.value or "—"))

# ---- Ticket Controls View ----
class TicketControlsView(discord.ui.View):
    def __init__(self): super().__init__(timeout=None)

    # Row 0
    @discord.ui.button(label="Übernehmen/Abgeben", style=discord.ButtonStyle.success, custom_id="ticket_claim", row=0)
    async def claim_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not is_ticket_staff(interaction.user):
            return await interaction.response.send_message("❌ Nur Team darf Tickets übernehmen.", ephemeral=True)
        ch_id = interaction.channel_id
        cur = _ticket_claims.get(ch_id)
        if cur == interaction.user.id:
            _ticket_claims.pop(ch_id, None)
            await update_ticket_status_embed(interaction.channel, status="Offen")
            await interaction.response.send_message("🧹 Ticket abgegeben.", ephemeral=True)
            await interaction.channel.send(f"👤 {interaction.user.mention} hat das Ticket **abgegeben**.")
        else:
            _ticket_claims[ch_id] = interaction.user.id
            await update_ticket_status_embed(interaction.channel, status="In Bearbeitung", claimer=interaction.user)
            await interaction.response.send_message("✅ Ticket übernommen.", ephemeral=True)
            await interaction.channel.send(f"👤 {interaction.user.mention} hat dieses Ticket **übernommen**.")

    @discord.ui.button(label="Sperren/Entsperren", style=discord.ButtonStyle.secondary, custom_id="ticket_lock", row=0)
    async def lock_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        ok, reason = is_ticket_controller(interaction)
        if not ok: return await interaction.response.send_message(reason, ephemeral=True)
        ch: discord.TextChannel = interaction.channel  # type: ignore
        owner_id = parse_owner_from_topic(getattr(ch, "topic", "") or "")
        if not owner_id: return await interaction.response.send_message("Owner nicht im Kanal-Topic gefunden.", ephemeral=True)
        try:
            owner = await interaction.guild.fetch_member(owner_id)
        except Exception:
            owner = None
        if not owner: return await interaction.response.send_message("Owner nicht gefunden.", ephemeral=True)
        ow = ch.overwrites_for(owner)
        locked = (ow.send_messages is False)
        # Toggle
        ow.view_channel = True
        ow.send_messages = not locked
        ow.attach_files = True
        ow.read_message_history = True
        try:
            await ch.set_permissions(owner, overwrite=ow)
            if locked:
                await update_ticket_status_embed(ch, status="In Bearbeitung")
                await interaction.response.send_message("🔓 Ticket entsperrt (User darf wieder schreiben).", ephemeral=True)
                await ch.send("🔓 Ticket **entsperrt**.")
            else:
                await update_ticket_status_embed(ch, status="Gesperrt")
                await interaction.response.send_message("🔒 Ticket gesperrt (User kann nicht schreiben).", ephemeral=True)
                await ch.send("🔒 Ticket **gesperrt**.")
        except discord.Forbidden:
            await interaction.response.send_message("Keine Rechte zum Ändern der Kanalrechte.", ephemeral=True)

    @discord.ui.button(label="Transcript", style=discord.ButtonStyle.secondary, custom_id="ticket_transcript", row=0)
    async def transcript_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        ok, reason = is_ticket_controller(interaction)
        if not ok: return await interaction.response.send_message(reason, ephemeral=True)
        file = await make_transcript(interaction.channel)  # type: ignore
        log_ch = await ensure_log_channel(interaction.guild)
        if log_ch:
            await log_ch.send(embed=discord.Embed(title="📄 Transcript erstellt",
                                                  description=f"Kanal: {interaction.channel.mention}\nVon: {interaction.user.mention}",
                                                  color=COLOR_BG), file=file)
        await interaction.response.send_message("📄 Transcript erstellt (ins Log gesendet).", ephemeral=True)

    # Row 1
    @discord.ui.button(label="Mitglied hinzufügen", style=discord.ButtonStyle.primary, custom_id="ticket_add", row=1)
    async def add_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        ok, reason = is_ticket_controller(interaction)
        if not ok: return await interaction.response.send_message(reason, ephemeral=True)
        await interaction.response.send_modal(AddMemberModal(interaction.channel))  # type: ignore

    @discord.ui.button(label="Mitglied entfernen", style=discord.ButtonStyle.secondary, custom_id="ticket_remove", row=1)
    async def remove_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        ok, reason = is_ticket_controller(interaction)
        if not ok: return await interaction.response.send_message(reason, ephemeral=True)
        await interaction.response.send_modal(RemoveMemberModal(interaction.channel))  # type: ignore

    @discord.ui.button(label="Umbenennen", style=discord.ButtonStyle.secondary, custom_id="ticket_rename", row=1)
    async def rename_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        ok, reason = is_ticket_controller(interaction)
        if not ok: return await interaction.response.send_message(reason, ephemeral=True)
        await interaction.response.send_modal(RenameModal(interaction.channel))  # type: ignore

    # Row 2
    @discord.ui.button(label="Ticket schließen", style=discord.ButtonStyle.danger, custom_id="ticket_close", row=2)
    async def close_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        ok, reason = is_ticket_controller(interaction)
        if not ok: return await interaction.response.send_message(reason, ephemeral=True)
        await interaction.response.send_modal(CloseModal(interaction.channel))  # type: ignore

# ---- Close helper ----
async def close_ticket(channel: discord.TextChannel, inter: discord.Interaction, reason: str = "—"):
    file = await make_transcript(channel)
    log_ch = await ensure_log_channel(inter.guild)
    if log_ch:
        await log_ch.send(embed=discord.Embed(title="Ticket geschlossen",
                                              description=f"Kanal: {channel.mention}\nVon: {inter.user.mention}\nGrund: {reason}",
                                              color=COLOR_DANGER), file=file)

    # Nutzer-Open-Map aufräumen
    ch_id = channel.id
    for uid, chans in list(_user_open_channels.items()):
        if ch_id in chans:
            chans.discard(ch_id)
            if not chans: _user_open_channels.pop(uid, None)
            break
    await inter.response.send_message("Ticket wird geschlossen …", ephemeral=True)
    try:
        await channel.delete(reason=f"Ticket geschlossen: {reason}")
    except discord.Forbidden:
        await inter.followup.send("Keine Rechte zum Löschen.", ephemeral=True)

# -------- Teamliste --------
def parse_team_sections(guild: discord.Guild) -> List[Dict]:
    if TEAMLIST_SECTIONS_JSON:
        try:
            data = json.loads(TEAMLIST_SECTIONS_JSON)
            for sec in data:
                sec["role_ids"] = [int(x) for x in sec.get("role_ids", [])]
            return data
        except Exception as e:
            log.error("TEAMLIST_SECTIONS parse failed: %s", e)
    return []

async def build_teamlist_embed(guild: discord.Guild) -> discord.Embed:
    sections = parse_team_sections(guild)
    parts: List[str] = []
    for sec in sections:
        block: List[str] = []
        for rid in sec.get("role_ids", []):
            role = guild.get_role(int(rid))
            if role:
                members = [m.mention for m in sorted(role.members, key=lambda m: m.display_name.lower())]
                block.append(f"**{role.name}**\n" + ("Keine Mitglieder" if not members else "\n".join(members)))
        if block: parts.append("\n\n".join(block))
    desc = "\n\n".join(parts) if parts else "Keine Rollen konfiguriert."
    e = discord.Embed(title="👥 Teamliste", description=desc[:4090], color=COLOR_BG)
    e.set_footer(text=TEAMLIST_FOOTER)
    return e

async def update_teamlist_message(guild: discord.Guild):
    if not TEAMLIST_CHANNEL_ID: return
    ch = guild.get_channel(TEAMLIST_CHANNEL_ID)
    if not isinstance(ch, discord.TextChannel): return
    emb = await build_teamlist_embed(guild)
    global TEAMLIST_MESSAGE_ID
    if TEAMLIST_MESSAGE_ID:
        try:
            msg = await ch.fetch_message(TEAMLIST_MESSAGE_ID)
            await msg.edit(embed=emb); return
        except Exception:
            pass
    try:
        existing = await find_bot_embed_message(ch, "👥 Teamliste")
        if existing:
            await existing.edit(embed=emb); TEAMLIST_MESSAGE_ID = existing.id; return
    except Exception:
        pass
    sent = await ch.send(embed=emb); TEAMLIST_MESSAGE_ID = sent.id

@tasks.loop(seconds=TEAMLIST_REFRESH_SECONDS)
async def teamlist_refresher():
    await bot.wait_until_ready()
    for g in bot.guilds:
        try: await update_teamlist_message(g)
        except Exception: log.exception("Teamliste Refresh fehlgeschlagen.")

# -------- Slash-Commands: Teamaktionen --------
def _role_list_str(roles: List[discord.Role]) -> str:
    return ", ".join([r.mention for r in roles if r.name != "@everyone"]) or "—"

if GUILD_ID:
    team = app_commands.Group(name="team", description="Team-/Rollen-Aktionen", guild_ids=[GUILD_ID])
else:
    team = app_commands.Group(name="team", description="Team-/Rollen-Aktionen")

@team.command(name="beitritt", description="Rolle geben + Beitritt-Embed posten")
@app_commands.checks.has_permissions(manage_roles=True)
async def team_beitritt(inter: discord.Interaction, member: discord.Member, role: discord.Role, grund: Optional[str] = ""):
    try:
        await member.add_roles(role, reason=grund or f"Über {inter.user}")
        e = discord.Embed(title="✅ Team-Beitritt",
                          description=f"{member.mention} **tritt {role.mention} bei**.",
                          color=COLOR_SUCCESS)
        if grund: e.add_field(name="Grund", value=grund, inline=False)
        e.add_field(name="Alle Rollen (neu)", value=_role_list_str(member.roles), inline=False)
        e.set_footer(text=TEAMLIST_FOOTER)
        await inter.response.send_message("✅ Rolle vergeben & Embed gesendet.", ephemeral=True)
        ch = inter.guild.get_channel(TEAM_ACTIONS_CHANNEL_ID) if TEAM_ACTIONS_CHANNEL_ID else inter.channel
        await ch.send(embed=e)
        await update_teamlist_message(inter.guild)
    except discord.Forbidden:
        await inter.response.send_message("❌ Keine Rechte, um diese Rolle zu vergeben.", ephemeral=True)

@team.command(name="kick", description="Rolle entziehen + Kick-Embed posten")
@app_commands.checks.has_permissions(manage_roles=True)
async def team_kick(inter: discord.Interaction, member: discord.Member, role: discord.Role, grund: Optional[str] = ""):
    try:
        await member.remove_roles(role, reason=grund or f"Über {inter.user}")
        e = discord.Embed(title="🛑 Team verlassen / Rolle entzogen",
                          description=f"{member.mention} **verlässt {role.mention}**.",
                          color=COLOR_DANGER)
        if grund: e.add_field(name="Grund", value=grund, inline=False)
        e.add_field(name="Alle Rollen (jetzt)", value=_role_list_str(member.roles), inline=False)
        e.set_footer(text=TEAMLIST_FOOTER)
        await inter.response.send_message("✅ Rolle entfernt & Embed gesendet.", ephemeral=True)
        ch = inter.guild.get_channel(TEAM_ACTIONS_CHANNEL_ID) if TEAM_ACTIONS_CHANNEL_ID else inter.channel
        await ch.send(embed=e)
        await update_teamlist_message(inter.guild)
    except discord.Forbidden:
        await inter.response.send_message("❌ Keine Rechte, um diese Rolle zu entziehen.", ephemeral=True)

@team.command(name="uprank", description="Alte Rolle entfernen, neue Rolle geben + Uprank-Embed")
@app_commands.checks.has_permissions(manage_roles=True)
async def team_uprank(inter: discord.Interaction, member: discord.Member, alte_rolle: discord.Role, neue_rolle: discord.Role, grund: Optional[str] = ""):
    try:
        if alte_rolle in member.roles:
            await member.remove_roles(alte_rolle, reason=f"Uprank: {grund or '—'}")
        await member.add_roles(neue_rolle, reason=f"Uprank: {grund or '—'}")
        e = discord.Embed(title="⬆️ Uprank",
                          description=f"{member.mention} **von {alte_rolle.mention} → {neue_rolle.mention}**",
                          color=0x3498db)
        if grund: e.add_field(name="Grund", value=grund, inline=False)
        e.add_field(name="Alle Rollen (neu)", value=_role_list_str(member.roles), inline=False)
        e.set_footer(text=TEAMLIST_FOOTER)
        await inter.response.send_message("✅ Uprank durchgeführt & Embed gesendet.", ephemeral=True)
        ch = inter.guild.get_channel(TEAM_ACTIONS_CHANNEL_ID) if TEAM_ACTIONS_CHANNEL_ID else inter.channel
        await ch.send(embed=e)
        await update_teamlist_message(inter.guild)
    except discord.Forbidden:
        await inter.response.send_message("❌ Keine Rechte für diese Rollenänderung.", ephemeral=True)

@team.command(name="derank", description="Höhere Rolle entfernen, niedrigere geben + Derank-Embed")
@app_commands.checks.has_permissions(manage_roles=True)
async def team_derank(inter: discord.Interaction, member: discord.Member, hohe_rolle: discord.Role, niedrige_rolle: discord.Role, grund: Optional[str] = ""):
    try:
        if hohe_rolle in member.roles:
            await member.remove_roles(hohe_rolle, reason=f"Derank: {grund or '—'}")
        await member.add_roles(niedrige_rolle, reason=f"Derank: {grund or '—'}")
        e = discord.Embed(title="⬇️ Derank",
                          description=f"{member.mention} **von {hohe_rolle.mention} → {niedrige_rolle.mention}**",
                          color=COLOR_WARN)
        if grund: e.add_field(name="Grund", value=grund, inline=False)
        e.add_field(name="Alle Rollen (neu)", value=_role_list_str(member.roles), inline=False)
        e.set_footer(text=TEAMLIST_FOOTER)
        await inter.response.send_message("✅ Derank durchgeführt & Embed gesendet.", ephemeral=True)
        ch = inter.guild.get_channel(TEAM_ACTIONS_CHANNEL_ID) if TEAM_ACTIONS_CHANNEL_ID else inter.channel
        await ch.send(embed=e)
        await update_teamlist_message(inter.guild)
    except discord.Forbidden:
        await inter.response.send_message("❌ Keine Rechte für diese Rollenänderung.", ephemeral=True)

bot.tree.add_command(team)

# ---- Utility ----
@bot.tree.command(name="ping", description="Lebt der Bot & sind Commands da?")
async def ping_cmd(inter: discord.Interaction):
    await inter.response.send_message("🏓 Pong! Slash-Commands funktionieren.", ephemeral=True)

@bot.tree.command(name="resync", description="Slash-Commands neu synchronisieren (nur Admins)")
@app_commands.checks.has_permissions(administrator=True)
async def resync_cmd(inter: discord.Interaction):
    try:
        if GUILD_ID:
            synced = await bot.tree.sync(guild=discord.Object(id=GUILD_ID))
            await inter.response.send_message(f"🔁 Resync OK ({len(synced)} Commands) – guild={GUILD_ID}", ephemeral=True)
        else:
            synced = await bot.tree.sync()
            await inter.response.send_message(f"🔁 Resync OK (global {len(synced)} cmds)", ephemeral=True)
    except Exception as e:
        await inter.response.send_message(f"❌ Resync-Fehler: {e}", ephemeral=True)

@bot.tree.command(name="ids", description="Zeigt Debug-IDs an (nur Admins)")
@app_commands.checks.has_permissions(administrator=True)
async def ids_cmd(inter: discord.Interaction):
    gids = [f"{g.name} ({g.id})" for g in bot.guilds]
    await inter.response.send_message(
        f"🪪 APPLICATION_ID: {APPLICATION_ID or '—'}\n"
        f"🧩 GUILD_ID env: {GUILD_ID or '—'}\n"
        f"📜 Guilds: {', '.join(gids) if gids else '—'}",
        ephemeral=True
    )

# ---- Ticket-Panel Command ----
@bot.tree.command(name="ticket-panel", description="Support-Center posten (Dropdown + Modal + Buttons)")
@app_commands.checks.has_permissions(manage_channels=True)
async def cmd_ticket_panel(inter: discord.Interaction):
    await inter.response.defer(ephemeral=True, thinking=False)
    ch = inter.channel if isinstance(inter.channel, discord.TextChannel) else None
    if not ch: return await inter.followup.send("❌ Bitte in einem Textkanal ausführen.", ephemeral=True)
    try:
        existing = await find_bot_embed_message(ch, "🎫 Support Center")
        emb = ticket_panel_embed()
        view = TicketPanelView(parse_categories())
        if existing:
            await existing.edit(embed=emb, view=view)
            return await inter.followup.send("✅ Support‑Center **aktualisiert**.", ephemeral=True)
        await ch.send(embed=emb, view=view)
        return await inter.followup.send("✅ Support‑Center **gepostet**.", ephemeral=True)
    except Exception as e:
        log.exception("ticket-panel failed")
        await inter.followup.send(f"❌ Fehler beim Posten/Aktualisieren: `{e}`", ephemeral=True)

@bot.tree.command(name="ticket-close", description="Ticket schließen (Transcript + löschen)")
@app_commands.checks.has_permissions(manage_channels=True)
async def cmd_ticket_close(inter: discord.Interaction, reason: str = "—"):
    ok, reason_txt = is_ticket_controller(inter)
    if not ok: return await inter.response.send_message(reason_txt, ephemeral=True)
    if not isinstance(inter.channel, discord.TextChannel):
        return await inter.response.send_message("Bitte im Ticket-Kanal nutzen.", ephemeral=True)
    await close_ticket(inter.channel, inter, reason)

# ---- Verify simple ----
@bot.tree.command(name="verify-embed", description="Kleines Verify mit Button posten")
@app_commands.checks.has_permissions(manage_guild=True)
async def cmd_verify_embed(inter: discord.Interaction):
    e = discord.Embed(title="✅ Verifizierung",
                      description="Klicke auf **Verifizieren**, um Zugriff auf alle Kanäle zu erhalten.",
                      color=COLOR_BG)
    e.set_footer(text=TEAMLIST_FOOTER)
    await inter.response.send_message(embed=e, view=VerifyView())

# ---- Verify SETUP ----
@bot.tree.command(name="verify-setup", description="Regelwerk + Banner + Verifizieren-Button posten")
@app_commands.checks.has_permissions(manage_guild=True)
async def verify_setup(inter: discord.Interaction, channel: Optional[discord.TextChannel] = None):
    await inter.response.defer(ephemeral=True, thinking=False)
    ch = channel or (inter.channel if isinstance(inter.channel, discord.TextChannel) else None)
    if not ch: return await inter.followup.send("❌ Bitte einen Textkanal angeben.", ephemeral=True)
    try:
        emb = build_verify_rules_embed()
        await ch.send(embed=emb, view=VerifyView())
        await inter.followup.send("✅ Verify-Panel gepostet.", ephemeral=True)
    except Exception as e:
        log.exception("verify-setup failed")
        await inter.followup.send(f"❌ Fehler beim Posten: `{e}`", ephemeral=True)

# -------- Welcome --------
def build_welcome_embed(member: discord.Member) -> discord.Embed:
    rules_link  = _chan_mention(WELCOME_RULES_CHANNEL_ID)
    ticket_link = _chan_mention(WELCOME_TICKET_CHANNEL_ID)
    desc = (
        f"**Herzlich Willkommen bei {PROJECT_NAME}!**\n\n"
        f"{member.mention}, verifiziere dich bitte in {rules_link} – **discord-regeln** – um alle Kanäle zu sehen.\n\n"
        f"Hast du Fragen zum Server oder zu den Regeln?\n"
        f"Erstelle jederzeit ein Ticket in {ticket_link}."
    )
    e = discord.Embed(description=desc, color=COLOR_BG)
    if WELCOME_BANNER_URL: e.set_image(url=WELCOME_BANNER_URL)
    e.set_footer(text=f"{PROJECT_NAME} • Viel Spaß!")
    return e

@bot.event
async def on_member_join(member: discord.Member):
    if not WELCOME_CHANNEL_ID: return
    try:
        ch = _get_text_channel(member.guild, WELCOME_CHANNEL_ID)
        if not ch: return
        await ch.send(embed=build_welcome_embed(member))
    except Exception:
        log.exception("welcome send failed")

@bot.tree.command(name="welcome-test", description="Welcome-Embed posten (nur Admins)")
@app_commands.checks.has_permissions(administrator=True)
async def welcome_test(inter: discord.Interaction, member: Optional[discord.Member] = None, channel: Optional[discord.TextChannel] = None):
    await inter.response.defer(ephemeral=True, thinking=False)
    m = member or inter.user
    ch = channel or (inter.channel if isinstance(inter.channel, discord.TextChannel) else None)
    if not ch: return await inter.followup.send("❌ Bitte einen Textkanal angeben.", ephemeral=True)
    try:
        await ch.send(embed=build_welcome_embed(m))
        await inter.followup.send("✅ Welcome-Embed gepostet.", ephemeral=True)
    except Exception as e:
        await inter.followup.send(f"❌ Fehler: {e}", ephemeral=True)

# -------- INFO --------
@bot.tree.command(name="info", description="Zeigt Bot-Status & Fähigkeiten")
async def info_cmd(inter: discord.Interaction):
    up = int(time.time() - START_TIME); d, r = divmod(up, 86400); h, r = divmod(r, 3600); m, s = divmod(r, 60)
    features = (
        f"{BULLET} **Welcome & Verify** (Banner, Button, Regeln)\n"
        f"{BULLET} **Tickets** (Support-Center, Modal, Claim, Lock, Transcript, Close)\n"
        f"{BULLET} **Team-Tools** (/team beitritt|kick|uprank|derank)\n"
        f"{BULLET} **Teamliste** (Auto-Refresh)\n"
        f"{BULLET} **Giveaway** (/giveaway start|end|reroll)\n"
        f"{BULLET} **Utility** (/ping, /resync, /ids)"
    )
    e = discord.Embed(title=f"{PROJECT_NAME} • Bot-Info", color=COLOR_BG)
    e.add_field(name="Funktionen", value=features, inline=False)
    e.add_field(name="Latenz", value=f"{round(bot.latency*1000)} ms")
    e.add_field(name="Uptime", value=f"{d}d {h}h {m}m {s}s")
    if inter.guild:
        e.add_field(name="Server", value=f"{inter.guild.name} ({inter.guild.id})")
        e.add_field(name="Mitglieder", value=str(inter.guild.member_count))
    e.add_field(name="discord.py", value=discord.__version__)
    e.add_field(name="Python", value=sys.version.split()[0])
    e.set_footer(text=TEAMLIST_FOOTER)
    await inter.response.send_message(embed=e, ephemeral=True)

# -------- GIVEAWAY (🎉) – robust + DEFER --------
async def fetch_message_from_input(inter: discord.Interaction, ident: str) -> Optional[discord.Message]:
    ident = (ident or "").strip()
    m = re.match(r"https://(?:ptb\.|canary\.)?discord\.com/channels/(\d+)/(\d+)/(\d+)", ident)
    if m:
        guild_id, channel_id, message_id = map(int, m.groups())
        if inter.guild and inter.guild.id != guild_id: return None
        ch = inter.guild.get_channel(channel_id) or await inter.guild.fetch_channel(channel_id)
        if isinstance(ch, discord.TextChannel):
            try: return await ch.fetch_message(message_id)
            except Exception: return None
    if ident.isdigit() and isinstance(inter.channel, discord.TextChannel):
        try: return await inter.channel.fetch_message(int(ident))
        except Exception: return None
    return None

async def pick_winners_from_reaction(msg: discord.Message, winners: int) -> List[int]:
    if not msg.reactions:
        try: msg = await msg.channel.fetch_message(msg.id)
        except Exception: return []
    rx = None
    for r in msg.reactions:
        if str(r.emoji) == "🎉" or getattr(r.emoji, "name", None) == "🎉":
            rx = r; break
    if not rx: return []
    ids: List[int] = []
    async for u in rx.users():
        if not u.bot and u.id not in ids: ids.append(u.id)
    if not ids: return []
    random.shuffle(ids)
    return ids[:max(1, min(winners, len(ids)))]

def format_mentions(guild: Optional[discord.Guild], user_ids: List[int]) -> str:
    out = []
    for uid in user_ids:
        m = guild.get_member(uid) if guild else None
        out.append(m.mention if m else f"<@{uid}>")
    return ", ".join(out)

giveaway = app_commands.Group(name="giveaway", description="Giveaway-Tools")
bot.tree.add_command(giveaway)

@giveaway.command(name="start", description="Giveaway starten (🎉-Reaction zum Teilnehmen)")
@app_commands.checks.has_permissions(manage_guild=True)
async def giveaway_start(inter: discord.Interaction, prize: str, duration: str,
                         winners: app_commands.Range[int,1,20]=1,
                         channel: Optional[discord.TextChannel]=None,
                         mention_role: Optional[discord.Role]=None):
    await inter.response.defer(ephemeral=True, thinking=False)
    secs = parse_duration_to_seconds(duration)
    if secs <= 0: return await inter.followup.send("❌ Dauer ungültig. Beispiel: `30m`, `2h30m`, `1d`.", ephemeral=True)
    ch = channel or (inter.channel if isinstance(inter.channel, discord.TextChannel) else None)
    if not ch: return await inter.followup.send("❌ Bitte einen Textkanal angeben.", ephemeral=True)
    end_ts = int(time.time()) + secs
    e = discord.Embed(title="🎉 Giveaway",
        description=f"**Preis:** {prize}\n**Gewinner:** {winners}\n**Ende:** <t:{end_ts}:R> ( <t:{end_ts}:f> )\n\nReagiere mit 🎉, um teilzunehmen!",
        color=COLOR_BRAND)
    e.set_footer(text=f"Hosted by {inter.user} • {TEAMLIST_FOOTER}")
    msg = await ch.send(content=(mention_role.mention if mention_role else None), embed=e)
    try: await msg.add_reaction("🎉")
    except Exception: pass
    await inter.followup.send("✅ Giveaway erstellt.", ephemeral=True)
    async def _auto_end():
        try:
            await asyncio.sleep(secs)
            fresh = await ch.fetch_message(msg.id)
            winner_ids = await pick_winners_from_reaction(fresh, winners)
            if not winner_ids:
                await ch.send(f"🎉 Giveaway beendet: **{prize}** – leider keine gültigen Teilnehmer.")
                return
            await ch.send(f"🎉 **Gewinner:** {format_mentions(fresh.guild, winner_ids)} – Preis: **{prize}** (Hosted by {inter.user.mention})")
        except Exception:
            log.exception("auto_end giveaway failed")
    asyncio.create_task(_auto_end())

@giveaway.command(name="end", description="Giveaway manuell beenden (Link oder Nachrichten-ID)")
@app_commands.checks.has_permissions(manage_guild=True)
async def giveaway_end(inter: discord.Interaction, message: str, winners: app_commands.Range[int,1,20]=1):
    await inter.response.defer(ephemeral=True, thinking=False)
    msg = await fetch_message_from_input(inter, message)
    if not msg: return await inter.followup.send("❌ Nachricht nicht gefunden. Sende Link oder ID.", ephemeral=True)
    try: msg = await msg.channel.fetch_message(msg.id)
    except Exception: pass
    prize = "Giveaway"
    if msg.embeds:
        em = msg.embeds[0]; m = re.search(r"\*\*Preis:\*\*\s*(.+)", em.description or "")
        if m: prize = m.group(1).strip()
    winner_ids = await pick_winners_from_reaction(msg, winners)
    if not winner_ids: return await inter.followup.send("😔 Keine gültigen Teilnehmer gefunden.", ephemeral=True)
    await msg.channel.send(f"🎉 **Gewinner:** {format_mentions(msg.guild, winner_ids)} – Preis: **{prize}** (manuell beendet von {inter.user.mention})")
    await inter.followup.send("✅ Giveaway beendet.", ephemeral=True)

@giveaway.command(name="reroll", description="Neue Gewinner ziehen (Link oder Nachrichten-ID)")
@app_commands.checks.has_permissions(manage_guild=True)
async def giveaway_reroll(inter: discord.Interaction, message: str, winners: app_commands.Range[int,1,20]=1):
    await inter.response.defer(ephemeral=True, thinking=False)
    msg = await fetch_message_from_input(inter, message)
    if not msg: return await inter.followup.send("❌ Nachricht nicht gefunden. Sende Link oder ID.", ephemeral=True)
    try: msg = await msg.channel.fetch_message(msg.id)
    except Exception: pass
    prize = "Giveaway"
    if msg.embeds:
        em = msg.embeds[0]; m = re.search(r"\*\*Preis:\*\*\s*(.+)", em.description or "")
        if m: prize = m.group(1).strip()
    winner_ids = await pick_winners_from_reaction(msg, winners)
    if not winner_ids: return await inter.followup.send("😔 Keine gültigen Teilnehmer gefunden.", ephemeral=True)
    await msg.channel.send(f"🔁 **Reroll!** Neue Gewinner: {format_mentions(msg.guild, winner_ids)} – Preis: **{prize}**")
    await inter.followup.send("✅ Reroll durchgeführt.", ephemeral=True)

# -------- on_ready & Sync --------
@bot.event
async def on_ready():
    bot.add_view(TicketControlsView())
    bot.add_view(TicketPanelView(parse_categories()))
    bot.add_view(VerifyView())  # persistent
    try:
        log.info("Logged in as %s (%s)", bot.user, bot.user.id if bot.user else "?")
        log.info("ENV GUILD_ID=%s APPLICATION_ID=%s", GUILD_ID, APPLICATION_ID or "—")
        if GUILD_ID:
            g = discord.Object(id=GUILD_ID)
            bot.tree.copy_global_to(guild=g)
            s = await bot.tree.sync(guild=g)
            log.info("Synced for guild %s: %s cmds", GUILD_ID, len(s))
        else:
            s = await bot.tree.sync()
            log.info("Global sync: %s cmds", len(s))
    except Exception:
        log.exception("Command sync failed")

    if TICKET_PANEL_AUTOPOST and TICKET_PANEL_CHANNEL_ID:
        ch = bot.get_channel(TICKET_PANEL_CHANNEL_ID)
        if isinstance(ch, discord.TextChannel):
            try:
                existing = await find_bot_embed_message(ch, "🎫 Support Center")
                if not existing:
                    await ch.send(embed=ticket_panel_embed(), view=TicketPanelView(parse_categories()))
            except Exception:
                log.exception("Ticket panel auto-post failed")

    if TEAMLIST_CHANNEL_ID:
        teamlist_refresher.start()

@bot.event
async def on_guild_join(guild: discord.Guild):
    try:
        if GUILD_ID and guild.id != GUILD_ID: return
        g = discord.Object(id=guild.id)
        bot.tree.copy_global_to(guild=g)
        s = await bot.tree.sync(guild=g)
        log.info("Synced on join for %s (%s): %s cmds", guild.name, guild.id, len(s))
    except Exception:
        log.exception("sync on join failed")

@bot.event
async def on_guild_channel_delete(channel: discord.abc.GuildChannel):
    if isinstance(channel, discord.TextChannel):
        ch_id = channel.id
        for uid, chans in list(_user_open_channels.items()):
            if ch_id in chans:
                chans.discard(ch_id)
                if not chans: _user_open_channels.pop(uid, None)

# -------- optional mini web (keep-alive) --------
async def _run_web():
    from aiohttp import web
    async def handle(request): return web.Response(text="ok")
    app = web.Application()
    app.add_routes([web.get("/", handle), web.get("/health", handle)])
    runner = web.AppRunner(app); await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", PORT); await site.start()
    log.info("Web server on :%s", PORT)

async def main():
    tasks = []
    if ENABLE_WEB: tasks.append(asyncio.create_task(_run_web()))
    tasks.append(asyncio.create_task(bot.start(TOKEN)))
    await asyncio.gather(*tasks)

if __name__ == "__main__":
    try: asyncio.run(main())
    except KeyboardInterrupt: log.info("Shutting down...")
