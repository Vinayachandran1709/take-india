import { displayTime } from "@/lib/time";
import { ArrowDownLeft, ArrowUpRight, CalendarDays, Check, CheckCheck, ChevronLeft, Clock3, MapPin, MessageCircle, Scissors, Ticket, UsersRound } from "lucide-react";
import type { ReactNode } from "react";
import { appointments } from "./home-content";
import s from "./home.module.css";

function Chip({ children, selected = false }: { children: ReactNode; selected?: boolean }) {
  return <span className={selected ? s.chosen : s.chip}>{children}</span>;
}
function StudioName() {
  return <div className={s.salon}><Scissors size={26}/><strong>Meera Salon</strong><small><MapPin size={12}/> Chennai</small></div>;
}
function ChatHead({ name }: { name: string }) {
  return <div className={s.chatHead}><ChevronLeft size={16}/><span>{name.charAt(0)}</span><strong>{name}</strong></div>;
}
export function StudioCard() {
  return <div className={s.studioCard} aria-hidden="true">
    <div className={s.cardEdge}><Scissors size={27}/><span>Chennai</span></div>
    <strong>Meera<br/>Salon</strong>
    <div className={s.cardBase}>Appointments<br/><b>typein.co/meera-salon</b></div>
  </div>;
}
export function AgendaSlip() {
  return <div className={s.agendaSlip} aria-hidden="true">
    <div className={s.slipHead}><CalendarDays size={18}/><b>Today’s agenda</b></div>
    {appointments.slice(0, 3).map(({ time, name, service }, i) => <div className={s.agendaLine} key={time}>
      <time>{time}</time><span><b>{name}</b><small>{service}</small></span>{i === 1 && <em className={s.new}>New</em>}
    </div>)}
  </div>;
}

export function bookingScreens() {
  return [
    <div key="share" className={s.chatScreen}><ChatHead name="Meera Salon"/><p className={s.bubble}>Hi Meera! Can I book a haircut for Saturday?</p><p className={s.out}>Of course. Choose a time here <ArrowDownLeft size={15}/></p><div className={s.linkPreview}><StudioName/><b>Book an appointment <ArrowUpRight size={16}/></b><small>typein.co/meera-salon</small></div></div>,
    <div key="service" className={s.phoneBody}><StudioName/><p className={s.hours}>Open today, 10:00 AM – 7:00 PM</p><h4>Choose a service</h4>{[["Signature Haircut","45 min","₹600"],["Hair Colour Consultation","30 min","₹300"],["Bridal Trial","90 min","₹2,000"]].map(([service,time,price]) => <div className={s.option} key={service}><strong>{service}</strong><small>{time} / {price}{service === "Bridal Trial" && " / ₹500 advance"}</small></div>)}</div>,
    <div key="time" className={s.phoneBody}><small>Meera Salon</small><h4>Signature Haircut</h4><p>45 minutes / ₹600</p><div className={s.pills}><Chip>Fri</Chip><Chip selected>Sat</Chip><Chip>Sun · Closed</Chip></div><h5>Available times</h5><div className={s.slots}>{["10:00","10:45","11:30","12:15","13:00","13:45"].map(t => t === "10:45" ? <del key={t}>{displayTime(t)}</del> : <Chip key={t} selected={t === "11:30"}>{displayTime(t)}</Chip>)}</div></div>,
    <div key="details" className={s.phoneBody}><small>Saturday, 11:30 AM</small><h4>Your details</h4><p>Signature Haircut at Meera Salon</p><div className={s.field}>Full name<b>Anita R.</b></div><div className={s.field}>Mobile number<b>+91 90000 00000</b></div><p className={s.consent}><Check size={15}/> Send me updates about this booking on WhatsApp</p><span className={s.mockButton}>Confirm booking</span></div>,
    <div key="booked" className={s.phoneBody}><span className={s.seal}><Check size={26}/></span><h4>Booking confirmed!</h4><p>Your haircut at Meera Salon</p><div className={s.receipt}><b>Signature Haircut</b><span>Sat, 11:30 AM – 12:15</span><small>Ref TP4821 / Pay at venue</small></div><span className={s.mockButton}>View or manage this booking</span><span className={s.under}>Add to calendar</span></div>,
    <div key="update" className={s.chatScreen}><ChatHead name="typein"/><p className={s.bubble}>Your booking is confirmed.<br/><br/>Signature Haircut at Meera Salon<br/>Saturday, 11:30 AM<br/><br/>View, cancel or reschedule your booking:<br/>typein.co/manage/…</p></div>,
  ];
}

export function Chats() {
  const chat = ["Hi, is Saturday free?", "Morning or evening?", "Morning please", "10 AM is taken. 11:30 AM?", "How much is a haircut?", "₹600 for 45 minutes", "Lovely. With Riya?", "Let me check her diary."];
  return <div className={s.pair} aria-hidden="true">
    <div className={s.chatPanel}><h3>On chat</h3><div className={s.thread}>{chat.map((line,i) => <span key={line} className={i % 2 ? s.out : s.bubble}>{line}</span>)}</div><div className={s.threadFoot}><Clock3 size={16}/> 8 messages, still checking</div></div>
    <div className={s.chatPanel}><h3>With typein</h3><div className={s.thread}><span className={s.bubble}>{chat[0]}</span><span className={s.out}>Choose a time here<br/><b>typein.co/meera-salon</b></span><div className={s.bookingTicket}><span><CheckCheck size={20}/> Booking confirmed</span><strong>Signature Haircut</strong><small>Saturday, 11:30 AM – 12:15 PM</small><small>Meera Salon / Pay at venue</small></div></div><div className={s.threadFoot}><Check size={16}/> Saturday appointment booked</div></div>
  </div>;
}

export function Formats() {
  return <div className={s.pair} aria-hidden="true">
    <div className={s.specimen}><div className={s.specHead}><Scissors/> Meera Salon</div><h3>Hair Colour Consultation</h3><p>30 minutes / ₹300</p><h4>Preferred professional</h4><div className={s.pills}><Chip>Riya</Chip><Chip>Sana</Chip><Chip selected>Anyone available</Chip></div><h4>Choose a time</h4><div className={s.pills}>{["11:00","11:30","12:00","15:30"].map(t => <Chip key={t} selected={t === "11:30"}>{displayTime(t)}</Chip>)}</div></div>
    <div className={s.specimen}><div className={s.specHead}><UsersRound/> Ananda Yoga</div><h3>Class timetable</h3><div className={s.pills}><Chip selected>All classes</Chip><Chip>Kavya</Chip></div>
    {[["Mon","7:00 AM – 8:00 AM","Morning Hatha","4 seats left"],["Tue","6:00 PM – 7:00 PM","Free Introduction","2 seats left"],["Wed","7:00 AM – 8:00 AM","Morning Hatha","Full"]].map(([day,time,title,status]) => <div key={day} className={s.classRow}><time>{day}</time><span><b>{title}</b><small>{time} / Kavya</small></span><Chip>{status}</Chip></div>)}</div>
  </div>;
}

export function Desk() {
  return <div className={s.desk} aria-hidden="true"><div className={s.browser}><i/><i/><i/><span>app.typein.co</span></div><div className={s.deskGrid}><div className={s.deskNav}><strong>typein.</strong>{["Agenda","Bookings","Customers","Services","Schedules","Settings","Billing"].map(name => <span key={name} data-current={name === "Bookings"}>{name}</span>)}</div>
    <div className={s.deskMain}><div className={s.deskTitle}><h3>Bookings</h3><span className={s.mockButton}>+ Add a booking</span></div><div className={s.pills}><Chip selected>Today</Chip><Chip>Upcoming</Chip><Chip>Past</Chip></div>
    {appointments.map(({ time, end, name, service }, i) => <div key={time} className={s.bookingRow}><time>{time} – {end}</time><span><b>{name}</b><small>{service}</small></span><div><Chip selected>Confirmed</Chip>{i === 2 && <small>Advance to verify</small>}{i === 0 && <small>Attended / No-show</small>}</div></div>)}</div></div></div>;
}

export function Policy() {
  return <div className={s.pair} aria-hidden="true"><div className={s.specimen}><div className={s.specHead}><Ticket/> Your booking</div><h3>Signature Haircut</h3><p>Saturday, 11:30 AM / Confirmed</p><div className={s.receipt}><b>Make changes before Friday, 11:30 AM</b><small>At or after that time, contact Meera Salon.</small></div><div className={s.pills}><Chip selected>Choose a new time</Chip><Chip>Cancel booking</Chip></div></div>
    <div className={s.specimen}><div className={s.specHead}><Clock3/> Business settings</div><h3>Change cutoff</h3><p>One rule for cancelling and rescheduling.</p><div className={s.pills}>{[0,2,6,12,24,48,72].map(n => <Chip key={n} selected={n === 24}>{n}h</Chip>)}</div></div></div>;
}

export function Advance() {
  return <div className={s.pair} aria-hidden="true"><div className={s.specimen}><div className={s.specHead}>Customer’s advance</div><div className={s.advanceTotal}><strong className={s.amount}>₹500</strong><span className={s.qrSketch} aria-hidden="true">{["1110011","1011001","1110111","0001010","1100110","1001101","1110011"].join("").split("").map((pixel, index) => <i key={index} data-ink={pixel === "1"}/>)}</span></div><p>Paying Meera Salon / Bridal Trial</p><span className={s.pending}>Slot held for 14:41</span><div className={s.payActions}><span className={s.mockButton}>Pay with UPI app</span><span className={s.under}>I’ve paid</span></div></div>
    <div className={s.specimen}><div className={s.specHead}>Owner’s booking record</div><h3>Divya K.</h3><p>Bridal Trial / Sat, 1:00 PM</p><span className={s.pending}>Advance claimed</span><p>Check your UPI app first, then mark the advance received.</p><span className={s.mockButton}>Mark received</span></div></div>;
}

export function Updates() {
  return <div className={s.pair} aria-hidden="true"><div className={s.chatPanel}><h3><MessageCircle size={18}/> Customer updates</h3><div className={s.thread}><div className={s.bubble}>Your booking is confirmed.<br/><b>Signature Haircut at Meera Salon</b><br/>Sat, 11:30 AM<br/>Manage: typein.co/manage/…</div><div className={s.bubble}>Your booking has been rescheduled.<br/><b>Signature Haircut at Meera Salon</b><br/>Mon, 12:15 PM<br/>Manage: typein.co/manage/…</div></div></div><div className={s.chatPanel}><h3><MessageCircle size={18}/> Your alert</h3><div className={s.thread}><div className={s.bubble}>New booking received.<br/><br/><b>Anita R. / Signature Haircut</b><br/>Sat, 11:30 AM<br/>Payment: Pay at venue</div></div></div></div>;
}
