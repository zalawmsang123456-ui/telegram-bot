import re
import sqlite3
import time
import threading
import telebot
from telebot import types

BOT_TOKEN = "8807620421:AAG0UAaneUA89QGZEkTrQDkQRa-d_Ir5jiA"
ADMIN_ID = 7545308482

bot = telebot.TeleBot(BOT_TOKEN)
conn = sqlite3.connect("user_permissions.db", check_same_thread=False)

# Database Table တည်ဆောက်ခြင်း
cursor = conn.cursor()
cursor.execute("CREATE TABLE IF NOT EXISTS users (user_id INTEGER PRIMARY KEY, status TEXT, name TEXT, username TEXT)")
conn.commit()
cursor.close()

# Global Dictionaries
active_timers = {}
last_mute_durations = {}  # User တစ်ဦးစီ၏ နောက်ဆုံး Mute Duration ကို မှတ်ထားရန်

def is_admin(user_id, chat_id):
    if user_id == ADMIN_ID:
        return True
    try:
        member = bot.get_chat_member(chat_id, user_id)
        return member.status in ["administrator", "creator"]
    except:
        return False

def check_private_permission(user_id):
    """Private Chat အတွက် User အသုံးပြုခွင့် ရှိ/မရှိ စစ်ဆေးပေးသည့် Helper Function"""
    if user_id == ADMIN_ID:
        return True, None
    local_cursor = conn.cursor()
    local_cursor.execute("SELECT status FROM users WHERE user_id = ?", (user_id,))
    row = local_cursor.fetchone()
    local_cursor.close()
    if row and row[0] == "approved":
        return True, None
    elif row and row[0] == "denied":
        return False, "❌ သင်သည် Admin ထံမှ အသုံးပြုခွင့် ငြင်းပယ်ခံထားရပါသည်။\n/start နှိပ်၍ ခွင့်ပြုချက် ပြန်လည်တောင်းဆိုနိုင်ပါသည်။"
    else:
        return False, "⏳ သင်သည် အသုံးပြုခွင့် စောင့်ဆိုင်းနေဆဲဖြစ်ပါသည်။"

def parse_time(time_str):
    match = re.match(r"^(\d+)\s*([a-zA-Z]+)$", time_str.strip().lower())
    if not match:
        return None
    val = int(match.group(1))
    unit = match.group(2)
    if unit in ["m", "min", "mins", "minute", "minutes"]:
        return val * 60
    elif unit in ["h", "hr", "hrs", "hour", "hours"]:
        return val * 3600
    elif unit in ["d", "day", "days"]:
        return val * 86400
    return None

def countdown_timer(chat_id, message_id, duration, full_name, uname, target_user_id):
    active_timers[message_id] = True
    end_time = time.time() + duration
    update_interval = 10
    
    while active_timers.get(message_id, False):
        remaining = int(end_time - time.time())
        if remaining <= 0:
            break
            
        m, s = divmod(remaining, 60)
        h, m = divmod(m, 60)
        d, h = divmod(h, 24)
        
        time_str = ""
        if d > 0: time_str += f"{d}d "
        if h > 0: time_str += f"{h}h "
        if m > 0: time_str += f"{m}m "
        if s > 0 or time_str == "": time_str += f"{s}s"
        
        msg_text = f"<code>👤 Name     : {full_name}\n👤 Username : {uname}\n🆔 User Id  : {target_user_id}</code>\n\nရလဒ်: 🔕 Mute ({time_str.strip()})"
        markup = types.InlineKeyboardMarkup()
        markup.add(types.InlineKeyboardButton("🔔 Unmute", callback_data=f"unmute_{target_user_id}"))
        
        try:
            bot.edit_message_text(chat_id=chat_id, message_id=message_id, text=msg_text, reply_markup=markup, parse_mode="HTML")
        except telebot.apihelper.ApiTelegramException as e:
            if e.error_code == 429: # Rate limit မိပါက ၅ စက္ကန့် စောင့်မည်
                time.sleep(5)
            pass
        except Exception:
            pass
            
        for _ in range(update_interval):
            if not active_timers.get(message_id, False) or time.time() >= end_time:
                break
            time.sleep(1)

    if active_timers.get(message_id, False):
        try:
            bot.delete_message(chat_id, message_id)
        except:
            pass
        active_timers.pop(message_id, None)

@bot.message_handler(func=lambda message: message.text and message.text.lower().strip() in [".off", "/off", ".on", "/on"])
def toggle_group_chat(message):
    if message.chat.id > 0:
        allowed, msg = check_private_permission(message.from_user.id)
        if not allowed:
            bot.reply_to(message, msg)
            return
        bot.reply_to(message, "❌ Invalid input")
        return
    if not is_admin(message.from_user.id, message.chat.id):
        bot.reply_to(message, "❌ ဒီ Command ကို Admin များသာ အသုံးပြုနိုင်ပါသည်။")
        return
    cmd = message.text.lower().strip()
    if cmd in [".off", "/off"]:
        try:
            bot.set_chat_permissions(chat_id=message.chat.id, permissions=types.ChatPermissions(can_send_messages=False, can_send_media_messages=False, can_send_other_messages=False, can_add_web_page_previews=False))
            bot.reply_to(message, "🔒 <b>Group Chat ကို ပိတ်လိုက်ပါပြီ။</b>", parse_mode="HTML")
        except Exception as e:
            bot.reply_to(message, f"❌ Group ပိတ်၍ မရပါ: {e}")
    elif cmd in [".on", "/on"]:
        try:
            bot.set_chat_permissions(chat_id=message.chat.id, permissions=types.ChatPermissions(can_send_messages=True, can_send_media_messages=True, can_send_other_messages=True, can_add_web_page_previews=True))
            bot.reply_to(message, "🔓 <b>Group Chat ကို ပြန်ဖွင့်လိုက်ပါပြီ။</b>", parse_mode="HTML")
        except Exception as e:
            bot.reply_to(message, f"❌ Group ဖွင့်၍ မရပါ: {e}")

@bot.message_handler(content_types=['new_chat_members'])
def welcome_new_members(message):
    group_name = message.chat.title if message.chat.title else "our Group"
    for new_member in message.new_chat_members:
        if new_member.id == bot.get_me().id:
            continue
        f_name = new_member.first_name if new_member.first_name else ""
        l_name = new_member.last_name if new_member.last_name else ""
        full_name = f"{f_name} {l_name}".strip() or "Friend"
        uname = new_member.username if new_member.username else "None"
        
        local_cursor = conn.cursor()
        local_cursor.execute("SELECT status FROM users WHERE user_id = ?", (new_member.id,))
        row = local_cursor.fetchone()
        if not row:
            local_cursor.execute("INSERT INTO users (user_id, status, name, username) VALUES (?, ?, ?, ?)", (new_member.id, "pending", full_name, uname))
        else:
            local_cursor.execute("UPDATE users SET name = ?, username = ? WHERE user_id = ?", (full_name, uname, new_member.id))
        conn.commit()
        local_cursor.close()
        
        welcome_text = f"🎉 <b>Welcome to {group_name}!</b>\n\nHello <a href='tg://user?id={new_member.id}'>{full_name}</a>, we are glad to have you here! ✨"
        markup = types.InlineKeyboardMarkup()
        markup.add(types.InlineKeyboardButton("❌ Close", callback_data="del_msg"))
        bot.send_message(message.chat.id, welcome_text, parse_mode="HTML", reply_markup=markup)

@bot.message_handler(commands=['user', 'users'])
@bot.message_handler(func=lambda message: message.text and message.text.lower().strip() in ['.user', '.users'])
def list_users(message):
    if message.chat.id > 0:
        allowed, msg = check_private_permission(message.from_user.id)
        if not allowed:
            bot.reply_to(message, msg)
            return
        if message.from_user.id != ADMIN_ID:
            bot.reply_to(message, "❌ Invalid input")
            return
    if not is_admin(message.from_user.id, message.chat.id):
        if message.chat.id > 0:
            bot.reply_to(message, "❌ Invalid input")
        return
    local_cursor = conn.cursor()
    local_cursor.execute("SELECT user_id, status FROM users WHERE user_id != ?", (ADMIN_ID,))
    rows = local_cursor.fetchall()
    if not rows:
        local_cursor.close()
        bot.reply_to(message, "Database ထဲတွင် User အချက်အလက် မရှိသေးပါ။")
        return
    for row in rows:
        u_id, status = row
        try:
            user_info = bot.get_chat(u_id)
            f_name = user_info.first_name if user_info.first_name else ""
            l_name = user_info.last_name if user_info.last_name else ""
            current_name = f"{f_name} {l_name}".strip() or "Unknown"
            current_uname = user_info.username if user_info.username else "None"
            local_cursor.execute("UPDATE users SET name = ?, username = ? WHERE user_id = ?", (current_name, current_uname, u_id))
            conn.commit()
        except:
            local_cursor_sub = conn.cursor()
            local_cursor_sub.execute("SELECT name, username FROM users WHERE user_id = ?", (u_id,))
            sub_row = local_cursor_sub.fetchone()
            local_cursor_sub.close()
            current_name = sub_row[0] if sub_row and sub_row[0] else "Unknown"
            current_uname = sub_row[1] if sub_row and sub_row[1] else "None"
        res_text = "✅ ခွင့်ပြုလိုက်ပါပြီ" if status == "approved" else "❌ ငြင်းပယ်ထားပါသည်"
        u_disp = f"@{current_uname}" if current_uname and current_uname != "None" else "မရှိပါ"
        admin_text = f"<code>👤 Name     : {current_name}\n👤 Username : {u_disp}\n🆔 User Id  : {u_id}</code>\n\nရလဒ်: {res_text}"
        markup = types.InlineKeyboardMarkup()
        markup.add(types.InlineKeyboardButton("✅ ခွင့်ပြု", callback_data=f"allow_{u_id}"), types.InlineKeyboardButton("❌ ငြင်းပယ်", callback_data=f"deny_{u_id}"))
        bot.send_message(ADMIN_ID, admin_text, reply_markup=markup, parse_mode="HTML")
    local_cursor.close()

@bot.message_handler(commands=['start'])
def start_bot(message):
    user_id = message.from_user.id
    if user_id == ADMIN_ID:
        bot.reply_to(message, "Admin ဖြစ်သည့်အတွက် အသုံးပြုခွင့် ရရှိပြီးပါပြီ။")
        return
    f_name = message.from_user.first_name if message.from_user.first_name else ""
    l_name = message.from_user.last_name if message.from_user.last_name else ""
    name = f"{f_name} {l_name}".strip() or "Unknown"
    uname = message.from_user.username if message.from_user.username else "None"
    local_cursor = conn.cursor()
    local_cursor.execute("SELECT status FROM users WHERE user_id = ?", (user_id,))
    row = local_cursor.fetchone()
    if row and row[0] == "approved":
        local_cursor.execute("UPDATE users SET name = ?, username = ? WHERE user_id = ?", (name, uname, user_id))
        conn.commit()
        bot.reply_to(message, "✅ သင်သည် အသုံးပြုခွင့် ရရှိပြီးသား ဖြစ်ပါသည်။")
        local_cursor.close()
        return
    local_cursor.execute("INSERT OR REPLACE INTO users (user_id, status, name, username) VALUES (?, ?, ?, ?)", (user_id, "pending", name, uname))
    conn.commit()
    local_cursor.close()
    u_disp = f"@{uname}" if uname and uname != "None" else "မရှိပါ"
    admin_text = f"<code>👤 Name     : {name}\n👤 Username : {u_disp}\n🆔 User Id  : {user_id}</code>\n\nရလဒ်: ⏳ စောင့်ဆိုင်းဆဲ"
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("✅ ခွင့်ပြု", callback_data=f"allow_{user_id}"), types.InlineKeyboardButton("❌ ငြင်းပယ်", callback_data=f"deny_{user_id}"))
    bot.send_message(ADMIN_ID, admin_text, reply_markup=markup, parse_mode="HTML")
    bot.reply_to(message, "အသုံးပြုခွင့်တောင်းဆိုချက်ကို Admin ထံ ပေးပို့လိုက်ပါပြီ။")

@bot.message_handler(func=lambda message: message.text and message.text.lower().startswith(('.mute', '/mute')))
def mute_command(message):
    if message.chat.id > 0:
        allowed, msg = check_private_permission(message.from_user.id)
        if not allowed:
            bot.reply_to(message, msg)
            return
        bot.reply_to(message, "❌ Invalid input")
        return
    if not is_admin(message.from_user.id, message.chat.id):
        bot.reply_to(message, "❌ ဒီ Command ကို Admin များသာ အသုံးပြုနိုင်ပါသည်။")
        return
    if not message.reply_to_message:
        bot.reply_to(message, "⚠️ Mute ချင်သော User ၏ စာ/ပုံ ကို Reply ပြန်ပြီး Command ရိုက်ပါ။")
        return
    target_user = message.reply_to_message.from_user
    if is_admin(target_user.id, message.chat.id):
        bot.reply_to(message, "❌ Admin ကို Mute လုပ်၍ မရပါ။")
        return
    args = message.text.split()
    duration = None
    until_date = None
    if len(args) > 1:
        duration = parse_time(args[1])
        if duration:
            until_date = int(time.time()) + duration

    # Target User ၏ Mute Duration ကို Dictionary တွင် မှတ်သားထားမည်
    last_mute_durations[target_user.id] = duration

    try:
        bot.restrict_chat_member(chat_id=message.chat.id, user_id=target_user.id, permissions=types.ChatPermissions(can_send_messages=False), until_date=until_date)
        f_name = target_user.first_name if target_user.first_name else ""
        l_name = target_user.last_name if target_user.last_name else ""
        full_name = f"{f_name} {l_name}".strip() or "Unknown"
        uname = f"@{target_user.username}" if target_user.username else "မရှိပါ"
        markup = types.InlineKeyboardMarkup()
        markup.add(types.InlineKeyboardButton("🔔 Unmute", callback_data=f"unmute_{target_user.id}"))
        
        if duration:
            msg_text = f"<code>👤 Name     : {full_name}\n👤 Username : {uname}\n🆔 User Id  : {target_user.id}</code>\n\nရလဒ်: 🔕 Mute (တွက်ချက်နေသည်...)"
            sent_msg = bot.reply_to(message, msg_text, reply_markup=markup, parse_mode="HTML")
            threading.Thread(target=countdown_timer, args=(message.chat.id, sent_msg.message_id, duration, full_name, uname, target_user.id)).start()
        else:
            msg_text = f"<code>👤 Name     : {full_name}\n👤 Username : {uname}\n🆔 User Id  : {target_user.id}</code>\n\nရလဒ်: 🔕 Mute (အကန့်အသတ်မရှိ)"
            bot.reply_to(message, msg_text, reply_markup=markup, parse_mode="HTML")
    except Exception as e:
        bot.reply_to(message, f"❌ Mute လုပ်၍ မရပါ: {e}")

@bot.message_handler(func=lambda message: message.text and message.text.lower().startswith(('.ban', '/ban')))
def ban_command(message):
    if message.chat.id > 0:
        allowed, msg = check_private_permission(message.from_user.id)
        if not allowed:
            bot.reply_to(message, msg)
            return
        bot.reply_to(message, "❌ Invalid input")
        return
    if not is_admin(message.from_user.id, message.chat.id):
        bot.reply_to(message, "❌ ဒီ Command ကို Admin များသာ အသုံးပြုနိုင်ပါသည်။")
        return
    if not message.reply_to_message:
        bot.reply_to(message, "⚠️ Ban ချင်သော User ၏ စာ/ပုံ ကို Reply ပြန်ပြီး Command ရိုက်ပါ။")
        return
    target_user = message.reply_to_message.from_user
    if is_admin(target_user.id, message.chat.id):
        bot.reply_to(message, "❌ Admin ကို Ban လုပ်၍ မရပါ။")
        return
    try:
        bot.ban_chat_member(chat_id=message.chat.id, user_id=target_user.id)
        markup = types.InlineKeyboardMarkup()
        markup.add(types.InlineKeyboardButton("🔓 Unban", callback_data=f"unban_{target_user.id}"))
        f_name = target_user.first_name if target_user.first_name else ""
        l_name = target_user.last_name if target_user.last_name else ""
        full_name = f"{f_name} {l_name}".strip() or "Unknown"
        uname = f"@{target_user.username}" if target_user.username else "မရှိပါ"
        msg_text = f"<code>👤 Name     : {full_name}\n👤 Username : {uname}\n🆔 User Id  : {target_user.id}</code>\n\nရလဒ်: 🚫 Ban လိုက်ပါပြီ"
        bot.reply_to(message, msg_text, reply_markup=markup, parse_mode="HTML")
    except Exception as e:
        bot.reply_to(message, f"❌ Ban လုပ်၍ မရပါ: {e}")

@bot.callback_query_handler(func=lambda call: True)
def handle_callbacks(call):
    # Group Chat တွင် Admin မဟုတ်ပါက မည်သည့် Callback Button ကိုမဆို နှိပ်ရင် Permission Denied ပြမည်
    if call.message.chat.id < 0:
        if not is_admin(call.from_user.id, call.message.chat.id):
            bot.answer_callback_query(call.id, "❌ Permission Denied!", show_alert=True)
            return

    data = call.data.split("_")
    action = data[0]
    
    if action in ["allow", "deny"]:
        u_id = int(data[1])
        cursor = conn.cursor()
        cursor.execute("SELECT status FROM users WHERE user_id = ?", (u_id,))
        row = cursor.fetchone()
        if row and ((row[0] == "approved" and action == "allow") or (row[0] == "denied" and action == "deny")):
            bot.answer_callback_query(call.id, "✅ လုပ်ဆောင်ပြီးသား ဖြစ်သည်", show_alert=True)
            cursor.close()
            return
        new_status = "approved" if action == "allow" else "denied"
        cursor.execute("UPDATE users SET status = ? WHERE user_id = ?", (new_status, u_id))
        conn.commit()
        cursor.execute("SELECT name, username FROM users WHERE user_id = ?", (u_id,))
        u_info = cursor.fetchone()
        cursor.close()
        name = u_info[0] if u_info and u_info[0] else "Unknown"
        uname = u_info[1] if u_info and u_info[1] else "None"
        u_disp = f"@{uname}" if uname != "None" else "မရှိပါ"
        bot.answer_callback_query(call.id, "✅ အောင်မြင်ပါသည်။")
        new_res = "✅ ခွင့်ပြုလိုက်ပါပြီ" if action == "allow" else "❌ ငြင်းပယ်ထားပါသည်"
        final_text = f"<code>👤 Name     : {name}\n👤 Username : {u_disp}\n🆔 User Id  : {u_id}</code>\n\nရလဒ်: {new_res}"
        try:
            bot.edit_message_text(final_text, call.message.chat.id, call.message.message_id, reply_markup=call.message.reply_markup, parse_mode="HTML")
        except:
            pass
        bot.send_message(u_id, f"{'✅ အသုံးပြုခွင့် ရရှိပါပြီ။' if action == 'allow' else '❌ အသုံးပြုခွင့် ငြင်းပယ်ခံရပါသည်။'}")
        
    elif action == "unmute":
        active_timers.pop(call.message.message_id, None)
        u_id = int(data[1])
        try:
            bot.restrict_chat_member(chat_id=call.message.chat.id, user_id=u_id, permissions=types.ChatPermissions(can_send_messages=True, can_send_media_messages=True, can_send_other_messages=True, can_add_web_page_previews=True))
            bot.answer_callback_query(call.id, "🔔 Unmute အောင်မြင်ပါသည်။", show_alert=True)
            user_info = bot.get_chat(u_id)
            full_name = f"{user_info.first_name or ''} {user_info.last_name or ''}".strip() or "Unknown"
            uname = f"@{user_info.username}" if user_info.username else "မရှိပါ"
            final_text = f"<code>👤 Name     : {full_name}\n👤 Username : {uname}\n🆔 User Id  : {u_id}</code>\n\nရလဒ်: 🔔 Unmute ပြုလုပ်ပြီးပါပြီ"
            markup = types.InlineKeyboardMarkup()
            markup.add(types.InlineKeyboardButton("🔕 Mute ပြန်လုပ်ရန်", callback_data=f"muteuser_{u_id}"))
            bot.edit_message_text(final_text, call.message.chat.id, call.message.message_id, reply_markup=markup, parse_mode="HTML")
        except Exception as e:
            bot.answer_callback_query(call.id, f"❌ Error: {e}", show_alert=True)
            
    elif action == "muteuser":
        u_id = int(data[1])
        # မူလ Mute ခဲ့ဖူးသော Duration အား ပြန်ယူမည်
        duration = last_mute_durations.get(u_id, None)
        until_date = int(time.time()) + duration if duration else None

        try:
            bot.restrict_chat_member(chat_id=call.message.chat.id, user_id=u_id, permissions=types.ChatPermissions(can_send_messages=False), until_date=until_date)
            bot.answer_callback_query(call.id, "🔕 Mute လိုက်ပါပြီ။", show_alert=True)
            user_info = bot.get_chat(u_id)
            full_name = f"{user_info.first_name or ''} {user_info.last_name or ''}".strip() or "Unknown"
            uname = f"@{user_info.username}" if user_info.username else "မရှိပါ"
            
            markup = types.InlineKeyboardMarkup()
            markup.add(types.InlineKeyboardButton("🔔 Unmute", callback_data=f"unmute_{u_id}"))

            if duration:
                # မူလ Duration အတိုင်း Timer ပြန်လည်စတင်ပေးခြင်း
                threading.Thread(target=countdown_timer, args=(call.message.chat.id, call.message.message_id, duration, full_name, uname, u_id)).start()
            else:
                final_text = f"<code>👤 Name     : {full_name}\n👤 Username : {uname}\n🆔 User Id  : {u_id}</code>\n\nရလဒ်: 🔕 Mute (အကန့်အသတ်မရှိ)"
                bot.edit_message_text(final_text, call.message.chat.id, call.message.message_id, reply_markup=markup, parse_mode="HTML")
        except Exception as e:
            bot.answer_callback_query(call.id, f"❌ Error: {e}", show_alert=True)
            
    elif action == "unban":
        u_id = int(data[1])
        try:
            bot.unban_chat_member(chat_id=call.message.chat.id, user_id=u_id, only_if_banned=True)
            bot.answer_callback_query(call.id, "🔓 Unban အောင်မြင်ပါသည်။", show_alert=True)
            user_info = bot.get_chat(u_id)
            full_name = f"{user_info.first_name or ''} {user_info.last_name or ''}".strip() or "Unknown"
            uname = f"@{user_info.username}" if user_info.username else "မရှိပါ"
            final_text = f"<code>👤 Name     : {full_name}\n👤 Username : {uname}\n🆔 User Id  : {u_id}</code>\n\nရလဒ်: 🔓 Unban ပြုလုပ်ပြီးပါပြီ"
            markup = types.InlineKeyboardMarkup()
            markup.add(types.InlineKeyboardButton("🚫 Ban ⚠️", callback_data=f"banuser_{u_id}"))
            bot.edit_message_text(final_text, call.message.chat.id, call.message.message_id, reply_markup=markup, parse_mode="HTML")
        except Exception as e:
            bot.answer_callback_query(call.id, f"❌ Error: {e}", show_alert=True)
            
    elif action == "banuser":
        u_id = int(data[1])
        try:
            bot.ban_chat_member(chat_id=call.message.chat.id, user_id=u_id)
            bot.answer_callback_query(call.id, "🚫 Ban လိုက်ပါပြီ။", show_alert=True)
            user_info = bot.get_chat(u_id)
            full_name = f"{user_info.first_name or ''} {user_info.last_name or ''}".strip() or "Unknown"
            uname = f"@{user_info.username}" if user_info.username else "မရှိပါ"
            final_text = f"<code>👤 Name     : {full_name}\n👤 Username : {uname}\n🆔 User Id  : {u_id}</code>\n\nရလဒ်: 🚫 Ban လိုက်ပါပြီ"
            markup = types.InlineKeyboardMarkup()
            markup.add(types.InlineKeyboardButton("🔓 Unban", callback_data=f"unban_{u_id}"))
            bot.edit_message_text(final_text, call.message.chat.id, call.message.message_id, reply_markup=markup, parse_mode="HTML")
        except Exception as e:
            bot.answer_callback_query(call.id, f"❌ Error: {e}", show_alert=True)
            
    elif action in ["del", "del_msg"]:
        bot.answer_callback_query(call.id)
        try:
            active_timers.pop(call.message.message_id, None)
            bot.delete_message(call.message.chat.id, call.message.message_id)
        except Exception:
            pass

@bot.message_handler(func=lambda message: True, content_types=['text', 'photo'])
def handle_messages(message):
    chat_id = message.chat.id
    user_id = message.from_user.id
    text = message.text or message.caption or ""
    f_name = message.from_user.first_name if message.from_user.first_name else ""
    l_name = message.from_user.last_name if message.from_user.last_name else ""
    current_name = f"{f_name} {l_name}".strip() or "Unknown"
    current_uname = message.from_user.username if message.from_user.username else "None"
    
    # Private Chat ဖြစ်ပြီး ခွင့်မပြုထားသော User ဖြစ်ပါက မည်သည့် Input စာပင် ပို့ပို့ (မှန်သည်ဖြစ်စေ၊ မှားသည်ဖြစ်စေ) 
    # Invalid input မပြဘဲ Permission စာတိုကိုသာ အလျင်ပြသမည်
    if chat_id > 0:
        allowed, perm_msg = check_private_permission(user_id)
        if not allowed:
            bot.reply_to(message, perm_msg)
            return

    update_cursor = conn.cursor()
    update_cursor.execute("SELECT name, username FROM users WHERE user_id = ?", (user_id,))
    row = update_cursor.fetchone()
    if row:
        old_name = row[0] if row[0] else "Unknown"
        old_uname = row[1] if row[1] else "None"
        name_changed = old_name != current_name
        uname_changed = old_uname != current_uname
        if chat_id < 0 and (name_changed or uname_changed):
            old_u_disp = f"@{old_uname}" if old_uname and old_uname != "None" else "မရှိပါ"
            new_u_disp = f"@{current_uname}" if current_uname != "None" else "မရှိပါ"
            lines = []
            lines.append(f"👤 Name     : {old_name if name_changed else current_name}" + (f" ➡️ {current_name}" if name_changed else ""))
            lines.append(f"👤 Username : {old_u_disp if uname_changed else new_u_disp}" + (f" ➡️ {new_u_disp}" if uname_changed else ""))
            lines.append(f"🆔 User Id  : {user_id}")
            info_msg = "🔄 <b>User Information Changed!</b>\n\n<code>" + "\n".join(lines) + "</code>"
            markup = types.InlineKeyboardMarkup()
            markup.add(types.InlineKeyboardButton("❌ Close", callback_data="del_msg"))
            bot.reply_to(message, info_msg, parse_mode="HTML", reply_markup=markup)
        if name_changed or uname_changed:
            update_cursor.execute("UPDATE users SET name = ?, username = ? WHERE user_id = ?", (current_name, current_uname, user_id))
            conn.commit()
    else:
        update_cursor.execute("INSERT INTO users (user_id, status, name, username) VALUES (?, ?, ?, ?)", (user_id, "approved" if chat_id < 0 else "pending", current_name, current_uname))
        conn.commit()
    update_cursor.close()
    
    url_pattern = r"(https?://\S+|t\.me/\S+|\b\w+\.(?:com|net|org|io|me|info|co)\b)"
    if chat_id < 0 and re.search(url_pattern, text, re.IGNORECASE):
        if not is_admin(user_id, chat_id):
            uname_text = f"@{current_uname}" if current_uname != "None" else "မရှိပါ"
            warning_text = f"⚠️ <b>Link ပို့ထားသည်ကို တွေ့ရှိရပါသည်။</b>\n\n<code>👤 Name     : {current_name}\n👤 Username : {uname_text}\n🆔 User Id  : {user_id}</code>\n\nရလဒ်: ⚠️ Link သတိပေးချက်"
            markup = types.InlineKeyboardMarkup()
            markup.add(types.InlineKeyboardButton("🚫 Ban ⚠️", callback_data=f"banuser_{user_id}"))
            bot.reply_to(message, warning_text, parse_mode="HTML", reply_markup=markup)
        return

    results = []
    calc_count = 0
    non_calc_count = 0
    lines = text.split("\n")
    for line in lines:
        cleaned_line = line.strip()
        if not cleaned_line:
            continue
        if re.search(url_pattern, cleaned_line, re.IGNORECASE):
            continue
            
        calc_match = re.match(r"^[\d\.\s\+\-\*\/\(\)]+$", cleaned_line) and re.search(r"[\+\-\*\/]", cleaned_line)
        if calc_match:
            try:
                expr = cleaned_line.replace(" ", "")
                res_val = eval(expr, {"__builtins__": None}, {})
                formatted_res = f"{res_val:g}" if isinstance(res_val, float) else f"{res_val}"
                results.append(f"🧮 <code>{expr} = {formatted_res}</code>")
                calc_count += 1
                continue
            except:
                pass
                
        matched = False
        
        # 1. MLBB Special Packages
        ml_spec_patterns = [
            (r"(\d+)\s*[\(\s]*(\d+)[\)\s]*(?:we|weekly\s*elite\s*package|weekly\s*elite)", "Weekly Elite"),
            (r"(\d+)\s*[\(\s]*(\d+)[\)\s]*(?:em|epic\s*monthly\s*package|epic\s*monthly)", "Epic Monthly"),
            (r"(\d+)\s*[\(\s]*(\d+)[\)\s]*(?:tp|twilight\s*passage|twilight)", "Twilight Passage"),
        ]
        for pat, pkg_name in ml_spec_patterns:
            m = re.search(pat, cleaned_line, re.IGNORECASE)
            if m:
                id_val, server = m.group(1), m.group(2)
                results.append(f"MLBB🆔 <code>{id_val} ({server})</code> {pkg_name}")
                matched = True
                non_calc_count += 1
                break
        if matched:
            continue
            
        # 2. MLBB Weekly Pass (WP)
        ml_wp_patterns = [
            r"(\d+)\s*[\(\s]*(\d+)[\)\s]*(?:([0-9]+)?\s*(?:weely|weel|weekly|week|wp)\s*(?:pass)?\s*([0-9]+)?)",
        ]
        for pat in ml_wp_patterns:
            m = re.search(pat, cleaned_line, re.IGNORECASE)
            if m:
                id_val = m.group(1)
                server = m.group(2)
                all_groups = m.groups()[2:]
                numbers = [g for g in all_groups if g is not None and g != ""]
                qty = numbers[0] if numbers else "1"
                results.append(f"MLBB🆔 <code>{id_val} ({server})</code> {qty}WP")
                matched = True
                non_calc_count += 1
                break
        if matched:
            continue
            
        # 3. MLBB Standard Patterns
        ml_pattern1 = r"(?:ml|mlbb)?\s*(\d+)\s*\(\s*(\d+)\s*\)(?:\s*([0-9\+\-\*\/\(\)\s]+))?"
        m1 = re.search(ml_pattern1, cleaned_line, re.IGNORECASE)
        if m1 and m1.group(1) and m1.group(2):
            id_val, server, dia = m1.groups()
            dia_val = f"{dia.strip()}💎" if dia and len(dia.strip()) < 15 else "⁉️"
            results.append(f"MLBB🆔 <code>{id_val} ({server})</code> {dia_val}")
            matched = True
            non_calc_count += 1
            continue
            
        ml_pattern2 = r"(?:ml|mlbb)\s+(\d+)\s+(\d+)(?:\s+([0-9\+\-\*\/\(\)\s]+))?"
        m2 = re.search(ml_pattern2, cleaned_line, re.IGNORECASE)
        if m2:
            id_val, server, dia = m2.groups()
            dia_val = f"{dia.strip()}💎" if dia and len(dia.strip()) < 15 else "⁉️"
            results.append(f"MLBB🆔 <code>{id_val} ({server})</code> {dia_val}")
            matched = True
            non_calc_count += 1
            continue
            
        ml_unbracketed = r"^(\d{8,11})\s+(\d{4})\s+([0-9\+\-\*\/\(\)\s]+)"
        m_unbr = re.search(ml_unbracketed, cleaned_line)
        if m_unbr:
            id_val, server, dia = m_unbr.groups()
            results.append(f"MLBB🆔 <code>{id_val} ({server})</code> {dia.strip()}💎")
            matched = True
            non_calc_count += 1
            continue
            
        # 4. PUBG Flexible Prime & Prime Plus
        pubg_flexible_prime_patterns = [
            (r"(\d{5,})\s+(?:([1-9]|1[0-2])\s*(?:m|month|months)?\s*(?:pp|prime\s*\+|\+)|(?:pp|prime\s*\+|\+)\s*([1-9]|1[0-2])\s*(?:m|month|months)?|prime\s*plus\s*([1-9]|1[0-2])\s*(?:m|month|months)?|([1-9]|1[0-2])\s*prime\s*plus)", "Prime+"),
            (r"(\d{5,})\s+(?:([1-9]|1[0-2])\s*(?:m|month|months)?\s*(?:p|prime)|(?:p|prime)\s*([1-9]|1[0-2])\s*(?:m|month|months)?|prime\s*([1-9]|1[0-2])\s*(?:m|month|months)?)", "Prime"),
        ]
        pubg_flexible_prime_patterns_rev = [
            (r"(?:([1-9]|1[0-2])\s*(?:m|month|months)?\s*(?:pp|prime\s*\+|\+)|(?:pp|prime\s*\+|\+)\s*([1-9]|1[0-2])\s*(?:m|month|months)?|prime\s*plus\s*([1-9]|1[0-2])\s*(?:m|month|months)?|([1-9]|1[0-2])\s*prime\s*plus)\s+(\d{5,})", "Prime+"),
            (r"(?:([1-9]|1[0-2])\s*(?:m|month|months)?\s*(?:p|prime)|(?:p|prime)\s*([1-9]|1[0-2])\s*(?:m|month|months)?|prime\s*([1-9]|1[0-2])\s*(?:m|month|months)?)\s+(\d{5,})", "Prime"),
        ]
        for pat, p_type in pubg_flexible_prime_patterns:
            m = re.search(pat, cleaned_line, re.IGNORECASE)
            if m:
                id_val = m.group(1)
                groups = [g for g in m.groups()[1:] if g is not None and g != ""]
                months = groups[0] if groups else "1"
                label = f"{months}M Prime+" if p_type == "Prime+" else f"{months}M Prime"
                results.append(f"PUBG🆔 <code>{id_val}</code> {label}")
                matched = True
                non_calc_count += 1
                break
        if matched:
            continue
            
        for pat, p_type in pubg_flexible_prime_patterns_rev:
            m = re.search(pat, cleaned_line, re.IGNORECASE)
            if m:
                groups = [g for g in m.groups()[:-1] if g is not None and g != ""]
                months = groups[0] if groups else "1"
                id_val = m.groups()[-1]
                label = f"{months}M Prime+" if p_type == "Prime+" else f"{months}M Prime"
                results.append(f"PUBG🆔 <code>{id_val}</code> {label}")
                matched = True
                non_calc_count += 1
                break
        if matched:
            continue
            
        # 5. PUBG Special Packs
        pubg_spec_patterns = [
            (r"(\d{5,})\s+(?:fp|first\s*purchase\s*pack|first\s*purchase)", "First Purchase"),
            (r"(\d{5,})\s+(?:fmp|upgradable\s*firearm\s*material\s*pack|firearm\s*material\s*pack|material\s*pack|material)", "Material Pack"),
            (r"(\d{5,})\s+(?:mep|mythic\s*emblem\s*pack|mythic\s*emblem)", "Mythic Emblem"),
            (r"(\d{5,})\s+(?:wme|weekly\s*mythic\s*emblem\s*value\s*pack|mythic\s*emblem\s*value\s*pack)", "Mythic Value Pack"),
            (r"(\d{5,})\s+(?:wd1|deals?\s*pack\s*1|weekly\s*deal\s*pack\s*1|deal\s*pack\s*1)", "Deal Pack 1"),
            (r"(\d{5,})\s+(?:wd2|deals?\s*pack\s*2|weekly\s*deal\s*pack\s*2|deal\s*pack\s*2)", "Deal Pack 2"),
        ]
        pubg_spec_patterns_rev = [
            (r"(?:fp|first\s*purchase\s*pack|first\s*purchase)\s+(\d{5,})", "First Purchase"),
            (r"(?:fmp|upgradable\s*firearm\s*material\s*pack|firearm\s*material\s*pack|material\s*pack|material)\s+(\d{5,})", "Material Pack"),
            (r"(?:mep|mythic\s*emblem\s*pack|mythic\s*emblem)\s+(\d{5,})", "Mythic Emblem"),
            (r"(?:wme|weekly\s*mythic\s*emblem\s*value\s*pack|mythic\s*emblem\s*value\s*pack)\s+(\d{5,})", "Mythic Value Pack"),
            (r"(?:wd1|deals?\s*pack\s*1|weekly\s*deal\s*pack\s*1|deal\s*pack\s*1)\s+(\d{5,})", "Deal Pack 1"),
            (r"(?:wd2|deals?\s*pack\s*2|weekly\s*deal\s*pack\s*2|deal\s*pack\s*2)\s+(\d{5,})", "Deal Pack 2"),
        ]
        for pat, pkg_name in pubg_spec_patterns:
            m = re.search(pat, cleaned_line, re.IGNORECASE)
            if m:
                id_val = m.group(1)
                results.append(f"PUBG🆔 <code>{id_val}</code> {pkg_name}")
                matched = True
                non_calc_count += 1
                break
        if matched:
            continue
            
        for pat, pkg_name in pubg_spec_patterns_rev:
            m = re.search(pat, cleaned_line, re.IGNORECASE)
            if m:
                id_val = m.group(1)
                results.append(f"PUBG🆔 <code>{id_val}</code> {pkg_name}")
                matched = True
                non_calc_count += 1
                break
        if matched:
            continue
            
        # 6. Fallback Server Only Detect (MLBB Server 4 digits)
        nums = re.findall(r"\b\d+\b", cleaned_line)
        if len(nums) == 2:
            n1, n2 = nums[0], nums[1]
            if len(n1) == 4 or len(n2) == 4:
                id_val = n1 if len(n1) != 4 else n2
                server = n1 if len(n1) == 4 else n2
                results.append(f"MLBB🆔 <code>{id_val} ({server})</code> ⁉️")
                matched = True
                non_calc_count += 1
                continue
                
        # 7. PUBG Standard Format (Amount & ID)
        pubg_pattern1 = r"(\d+)\s+(\d{5,})"
        pubg_pattern2 = r"(\d{5,})\s+(\d+)"
        m_p1 = re.search(pubg_pattern1, cleaned_line)
        if m_p1:
            amount, id_val = m_p1.groups()
            amount_val = "⁉️" if len(amount) >= 6 else f"{amount}UC"
            results.append(f"PUBG🆔 <code>{id_val}</code> {amount_val}")
            matched = True
            non_calc_count += 1
            continue
            
        m_p2 = re.search(pubg_pattern2, cleaned_line)
        if m_p2:
            id_val, amount = m_p2.groups()
            amount_val = "⁉️" if len(amount) >= 6 else f"{amount}UC"
            results.append(f"PUBG🆔 <code>{id_val}</code> {amount_val}")
            matched = True
            non_calc_count += 1
            continue
            
        # 8. Single PUBG ID Match
        found_ids = re.findall(r"\b\d{7,11}\b", cleaned_line)
        if found_ids:
            results.append(f"PUBG🆔 <code>{found_ids[0]}</code> ⁉️")
            matched = True
            non_calc_count += 1

    # ရလဒ် ထွက်ပေါ်လာခြင်း ရှိ/မရှိ စစ်ဆေးပြီး Output ပြသခြင်း
    if results:
        proc_msg = bot.reply_to(message, "⏳ Processing...")
        reply_text = "\n=========================\n".join(results)
        if calc_count > 0 and non_calc_count == 0:
            title_text = "🧮 Calculation Result"
            markup = None
        else:
            title_text = "⬇️🆔 Copy ✅⬇️"
            markup = types.InlineKeyboardMarkup()
            markup.add(types.InlineKeyboardButton("🆔 Delete ❌", callback_data="del_msg"))
        try:
            bot.edit_message_text(chat_id=chat_id, message_id=proc_msg.message_id, text=f"{title_text}\n\n{reply_text}", parse_mode="HTML", reply_markup=markup)
        except Exception:
            pass
    else:
        # Private Chat တွင် အထက်ပါ Pattern များ မမိဘဲ အသုံးပြုခွင့်ရရှိပြီးသူ (Approved/Admin) များ ပို့ပါက ❌ Invalid input ပြမည်
        if chat_id > 0:
            bot.reply_to(message, "❌ Invalid input")

while True:
    try:
        print("✅ Bot စတင်အလုပ်လုပ်နေပါပြီ...")
        bot.polling(none_stop=True, interval=0, timeout=20)
    except KeyboardInterrupt:
        print("\n🛑 Bot ကို ရပ်တန့်လိုက်ပါပြီ။")
        break
    except Exception as e:
        print(f"❌ Error: {e} - ပြန်လည်ချိတ်ဆက်နေသည်...")
        time.sleep(5)
