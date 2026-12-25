import { Fab, SvgIcon, Zoom } from "@mui/material";
import { useEffect, useState } from "react";

/** A round button that appears after scrolling down and returns to the top of the page. */
export default function BackToTop() {
  const [show, setShow] = useState(false);
  useEffect(() => {
    const onScroll = () => setShow(window.scrollY > 500);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);
  const toTop = () => {
    const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    window.scrollTo({ top: 0, behavior: calm ? "auto" : "smooth" });
  };
  return (
    <Zoom in={show} unmountOnExit>
      <Fab size="medium" color="primary" aria-label="Back to top" title="Back to top" onClick={toTop}
        sx={{ position: "fixed", right: 20, bottom: 20 }}>
        <SvgIcon><path d="M12 4l-8 8 1.4 1.4L11 7.8V20h2V7.8l5.6 5.6L20 12z" /></SvgIcon>
      </Fab>
    </Zoom>
  );
}
