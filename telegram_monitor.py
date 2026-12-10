"""Read-only Telegram command router; offline, no token or network access."""
from datetime import datetime, timezone


def reply(update, *, allowed_users, chat_id, status, metrics=None):
    """Return plain text for an authorized private message, or None. No side effects."""
    if not isinstance(update, dict): return None
    msg=update.get('message')
    if not isinstance(msg,dict): return None
    sender=msg.get('from'); chat=msg.get('chat')
    if not isinstance(sender,dict) or not isinstance(chat,dict): return None
    uid=sender.get('id'); cid=chat.get('id')
    if type(uid) is not int or type(cid) is not int or uid not in allowed_users or cid!=chat_id or chat.get('type')!='private' or sender.get('is_bot') is not False: return None
    text=msg.get('text')
    if not isinstance(text,str) or len(text)>256: return None
    command=text.strip()
    if command=='/help': return '/status /health /stats /help — research only; no trading controls.'
    if command not in ('/status','/health','/stats'): return 'Unsupported command. Use /help.'
    if not isinstance(status,dict) or status.get('mode')!='research' or type(status.get('paused')) is not bool:
        return 'Research state unavailable or unsafe.'
    if command=='/status': return 'Mode: research\nPaused: '+str(status['paused'])+'\nTrading: disabled'
    if command=='/health': return 'State provider: available\nExchange, database, stops and host: not independently checked.'
    if not isinstance(metrics,dict): return 'No research metrics available.'
    from decimal import Decimal, InvalidOperation
    lines=['Scenario results only']
    for key in ('final','return_pct','drawdown_pct','sharpe'):
        try: n=Decimal(str(metrics.get(key)))
        except (InvalidOperation,ValueError): continue
        if n.is_finite() and abs(n)<=Decimal('1e15'): lines.append(f'{key}: {n:.4f}')
    return '\n'.join(lines)


def observed_reply(update, *, allowed_users, chat_id, observation):
    """Use the same validated, read-only observation as the research UI."""
    state=observation.get('engine_observation',{}) if isinstance(observation,dict) else {}
    valid=state.get('state') in ('recent_report','paused','halted','error_reported')
    paused=state.get('paused')
    status={'mode':'research','paused':paused} if valid and type(paused) is bool else None
    answer=reply(update,allowed_users=allowed_users,chat_id=chat_id,status=status)
    if answer is None: return answer
    command=update['message']['text'].strip()
    if command in ('/status','/health'):
        if status is not None: answer+='\nPaper observation: '+state['state']
        if state.get('liveness_verified') is True and type(state.get('worker_alive')) is bool:
            answer+='\nPaper process: responded; worker: '+('alive' if state['worker_alive'] else 'stopped')
        elif status is not None: answer+='\nProcess liveness: not independently checked.'
    return answer
