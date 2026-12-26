export const homeHeadline = "WhatsApp store for your service business";
export const homeDescription = "Show your services, prices and availability on your own storefront. Customers can book from WhatsApp, Instagram or Google without installing an app.";

export const film = {
  src: "/home/typein-film.mp4",
  poster: "/home/typein-film.webp",
  width: 720,
  height: 1278,
  duration: "1:18",
} as const;

export const journey = [
  ["Visit the store", "Anita opens Meera Salon’s storefront from a conversation."],
  ["Pick a service", "Anita chooses a 45-minute signature haircut for ₹600."],
  ["Choose a time", "She selects Saturday at 11:30 AM from the available times."],
  ["Add details", "She enters her name and mobile number and confirms."],
  ["Booked", "Her pay-at-venue haircut is confirmed. She can save it or manage her booking."],
  ["On WhatsApp", "Anita taps once to send her booking to Meera Salon’s own WhatsApp number, and keeps her booking link."],
] as const;

export const appointments = [
  { time: "10:00", end: "10:45", name: "Priya S.", service: "Signature Haircut" },
  { time: "11:30", end: "12:15", name: "Anita R.", service: "Signature Haircut" },
  { time: "13:00", end: "14:30", name: "Divya K.", service: "Bridal Trial" },
  { time: "16:00", end: "16:30", name: "Meena K.", service: "Hair Colour Consultation" },
] as const;

export const setup = [
  ["Add your business", "Add your services, prices and opening hours. Your store gives customers a place to browse and book without building a separate website."],
  ["Share your link", "Put it in your Instagram bio, WhatsApp replies or Google profile. Print your QR code for the counter."],
  ["Run your day", "See who’s coming, add a walk-in and mark attendance from the same dashboard."],
] as const;

export const audiences = [
  ["Salons", "Haircuts, colour and styling"],
  ["Nail studios", "Manicures, extensions and nail art"],
  ["Bridal studios", "Trials and consultations"],
  ["Beauty clinics", "Skin and beauty consultations"],
  ["Wellness clinics", "Consultations and therapy sessions"],
  ["Yoga & dance studios", "Scheduled classes with seat limits"],
] as const;

export const principles = [
  ["No app or login", "Customers book with their name and mobile number. A WhatsApp account is optional."],
  ["Your money, direct", "Collect at the venue or ask for an advance to your own UPI ID."],
  ["No commission", "Pay a flat monthly price. Keep the value of each booking."],
  ["Availability checked", "Each appointment or class seat is checked again at confirmation."],
  ["Your customer list", "Look up a customer or export the list to CSV."],
  ["Share it anywhere", "Show your store on Instagram or Google, share it in a chat, or display your QR code at the counter."],
] as const;

export const included = [
  "Your own service storefront", "Multiple services and class timetables", "Teachers and available seats",
  "Customer cancel and reschedule within your policy", "A bookings dashboard",
];

export const faqs = [
  ["How do I get started?", "Sign up with an email address and password. Your free trial starts when you finish setup. Add your business, first service and hours, then introduce customers to your store."],
  ["Do my customers need an app or an account?", "No. They can book from Instagram, Google, a chat or your QR code. Messages go between your customers and your own WhatsApp number."],
  ["Can one business offer different services?", "Yes. Your store can list multiple services and scheduled classes, each with its own availability."],
  ["Can customers change a booking?", "Customers can open their confirmation to cancel or reschedule when the business’s policy permits it."],
  ["Can I add bookings that come by phone or walk-in?", "Yes. Add them in your dashboard using the same available times and seats."],
  ["Do my stylists or teachers get their own login?", "You manage the schedule from one owner account. Add staff or teachers so customers can book their available times."],
  ["Does typein collect customer payments?", "Customers pay your business directly at the venue or by UPI. You verify an advance in your own UPI app."],
] as const;
