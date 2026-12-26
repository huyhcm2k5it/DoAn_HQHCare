import { useLayoutEffect, useRef, useState } from 'react';
import { CalendarDays, MessageCircle, RotateCcw, Send, X } from 'lucide-react';
import { Link } from 'react-router-dom';
import { Feedback } from './Feedback';
import { SlotCard } from './SlotCard';
import { useChat } from './useChat';
import type { WidgetProps } from './types';
import './chat.css';

export function ChatWidget({
  transport,
  onHandoff,
  isFaqUnavailable,
}: WidgetProps) {
  const [open, setOpen] = useState(false);
  const [generation, setGeneration] = useState(0);
  const launcher = useRef<HTMLButtonElement>(null);
  const returnFocus = useRef(false);
  useLayoutEffect(() => {
    if (!open && returnFocus.current) launcher.current?.focus();
    returnFocus.current = open;
  }, [open]);
  function close() {
    setOpen(false);
  }
  return (
    <div className="hqh-chat">
      <button
        ref={launcher}
        type="button"
        className="hqh-chat-launch"
        hidden={open}
        onClick={() => setOpen(true)}
        aria-label="Mở trợ lý lịch khám"
      >
        <MessageCircle size={21} aria-hidden="true" /> <span>Hỏi trợ lý</span>
      </button>
      {open && (
        <section
          aria-label="Trợ lý lịch khám"
          className="hqh-chat-panel"
          onKeyDown={(e) => {
            if (e.key === 'Escape') close();
          }}
        >
          <header>
            <MessageCircle size={24} aria-hidden="true" />
            <div>
              <strong>Trợ lý lịch khám</strong>
              <small>HQH Care AI</small>
            </div>
            <button
              type="button"
              onClick={close}
              aria-label="Kết thúc trò chuyện"
              title="Kết thúc trò chuyện"
            >
              <X size={22} aria-hidden="true" />
            </button>
          </header>
          <Conversation
            key={generation}
            transport={transport}
            isFaqUnavailable={isFaqUnavailable}
            restart={() => setGeneration((previous) => previous + 1)}
            onHandoff={(card) => {
              close();
              onHandoff(card);
            }}
          />
          <Link to="/patient/appointments/new" onClick={close}>
            <CalendarDays size={16} aria-hidden="true" /> Tự tìm lịch khám
          </Link>
        </section>
      )}
    </div>
  );
}

function Conversation({
  restart,
  ...props
}: WidgetProps & { restart: () => void }) {
  const { lines, cards, send, busy, failure, retry } = useChat(props);
  const [draft, setDraft] = useState('');
  const log = useRef<HTMLDivElement>(null);
  const latest = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const disabled = busy || !!failure;
  useLayoutEffect(() => {
    const box = log.current;
    if (box)
      box.scrollTop = failure
        ? box.scrollHeight
        : (latest.current?.offsetTop ?? 0);
  }, [lines, failure]);
  useLayoutEffect(() => {
    input.current?.focus();
  }, []);
  return (
    <>
      <div
        ref={log}
        className="hqh-chat-log"
        role="log"
        aria-label="Cuộc trò chuyện"
      >
        {lines.length === 0 && (
          <div className="hqh-chat-welcome">
            <strong>Bạn cần hỗ trợ gì?</strong>
            <p>
              Cho mình biết khoa và ngày bạn muốn khám, hoặc hỏi về thủ tục
              trước khi đến.
            </p>
            {['Tìm lịch khám mắt', 'Cần mang giấy tờ gì?'].map((text) => (
              <button key={text} type="button" onClick={() => send(text)}>
                {text}
              </button>
            ))}
          </div>
        )}
        {lines.map((line, i) => (
          <div
            key={i}
            ref={i === lines.length - 1 ? latest : undefined}
            className={'hqh-chat-line hqh-chat-' + line.from}
          >
            <span>{line.text}</span>
            {line.from === 'assistant' && (
              <>
                {line.lookup && i === lines.length - 1 && (
                  <button
                    type="button"
                    className="hqh-chat-lookup"
                    disabled={disabled}
                    onClick={() => send(line.lookup!)}
                  >
                    <RotateCcw size={14} aria-hidden="true" /> Tra lại
                  </button>
                )}
                <Feedback messageId={line.id} transport={props.transport} />
              </>
            )}
          </div>
        ))}
        {busy && <p role="status">Đang tra cứu…</p>}
        {!!cards.length && (
          <ol aria-label="Lịch gợi ý">
            {cards.map((card, i) => (
              <SlotCard
                key={card.suggestion_id}
                card={card}
                disabled={disabled}
                onChoose={() =>
                  send('Chọn lịch thứ ' + ['nhất', 'hai', 'ba'][i], card)
                }
              />
            ))}
          </ol>
        )}
        {failure && (
          <div className="hqh-chat-error">
            <p role="alert">{failure.message}</p>
            {failure.retry && (
              <button type="button" onClick={retry}>
                Gửi lại
              </button>
            )}
            <button type="button" onClick={restart}>
              <RotateCcw size={14} aria-hidden="true" /> Bắt đầu lại
            </button>
          </div>
        )}
      </div>
      <form
        className="hqh-chat-compose"
        onSubmit={(e) => {
          e.preventDefault();
          if (disabled || !draft.trim()) return;
          send(draft);
          setDraft('');
          input.current?.focus();
        }}
      >
        <input
          ref={input}
          aria-label="Tin nhắn"
          placeholder="Nhập câu hỏi…"
          autoComplete="off"
          maxLength={2000}
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          readOnly={!!failure}
        />
        <button
          type="submit"
          aria-label="Gửi tin nhắn"
          disabled={disabled || !draft.trim()}
        >
          <Send size={18} aria-hidden="true" />
        </button>
      </form>
    </>
  );
}
