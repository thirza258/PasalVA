import {memo} from "react";

const BookFrame = memo(({ children }) => (
  <div className="w-full max-w-2xl bg-amber-50 rounded-xl shadow-2xl border border-amber-300 overflow-hidden flex flex-col h-[85vh] relative font-serif">
    {/* Paper texture & ruled lines */}
    <div className="absolute inset-0 bg-[linear-gradient(transparent,transparent_29px,#e5d5b8_30px)] bg-[size:100%_30px] opacity-40 pointer-events-none" />
    {/* Book spine gradients */}
    <div className="absolute left-0 top-0 bottom-0 w-3 bg-gradient-to-r from-amber-200/60 to-transparent z-10" />
    <div className="absolute right-0 top-0 bottom-0 w-3 bg-gradient-to-l from-amber-200/60 to-transparent z-10" />
    {children}
  </div>
));

export default BookFrame;