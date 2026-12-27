import { useLayoutEffect, useRef } from "react";

const paths = {
  overview: "M3 3h7v8H3zM14 3h7v5h-7zM3 15h7v6H3zM14 12h7v9h-7z",
  projects: "M3 6a2 2 0 0 1 2-2h5l2 3h7a2 2 0 0 1 2 2v10H3zM3 10h18",
  issues: "M12 3 2 20h20L12 3Zm0 6v5m0 3v.1",
  repairs: "M14 5a6 6 0 0 0-1 6L3 20l2 2 10-9a6 6 0 0 0 7-7l-4 4-3-3 4-4a6 6 0 0 0-5 2z",
  library: "M3 4h4v16H3zM8 4h4v16H8zM14 5l4-1 4 15-4 1z",
  statistics: "M3 3v18h18M7 17v-5m5 5V6m5 11V9",
  profile: "M16 7a4 4 0 1 0-8 0 4 4 0 0 0 8 0ZM4 21v-2a6 6 0 0 1 6-5h4a6 6 0 0 1 6 5v2z",
  settings: "M12 2l9 5v10l-9 5-9-5V7zM16 12a4 4 0 1 0-8 0 4 4 0 0 0 8 0Z",
  scan: "M3 8V5a2 2 0 0 1 2-2h3m8 0h3a2 2 0 0 1 2 2v3M3 16v3a2 2 0 0 0 2 2h3m8 0h3a2 2 0 0 0 2-2v-3M3 12h18M8 8h8M8 16h5",
  history: "M3 11a9 9 0 1 1 2 7M3 5v6h6m3-4v5l3 2",
  review: "M9 5H6a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7a2 2 0 0 0-2-2h-3M9 3h6v4H9zM8 14l3 3 5-6",
  compare: "M3 7h17l-4-4m5 14H4l4 4M7 11v2m10-2v2",
  book: "M12 6C9 4 5 4 2 5v14c3-1 7-1 10 1 3-2 7-2 10-1V5c-3-1-7-1-10 1v14",
  api: "M9 8 5 12l4 4m6-8 4 4-4 4M6 3H3v18h3M18 3h3v18h-3",
  external: "M7 17 18 6M7 6h11v11",
  arrow: "M4 12h16m-6-6 6 6-6 6",
  back: "M20 12H4m6 6-6-6 6-6",
  down: "m6 9 6 6 6-6",
  right: "m9 6 6 6-6 6",
  menu: "M3 5h18v14H3zM9 5v14",
  wallet: "M20 8V5a1 1 0 0 0-1-1H5a2 2 0 0 0 0 4h15a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H5a2 2 0 0 1-2-2V6m18 6h-5a2 2 0 0 0 0 4h5m-5-2h.1",
  moon: "M21 14A9 9 0 1 1 10 3a7 7 0 0 0 11 11Z",
  sun: "M7 12a5 5 0 1 0 10 0 5 5 0 1 0-10 0M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1 1m12 12 1 1M5 19l1-1M18 6l1-1",
  help: "M2 12a10 10 0 1 0 20 0 10 10 0 1 0-20 0M9 9a3 3 0 1 1 5 2c-1 1-2 1-2 3m0 3h.1",
  shield: "m12 2 8 3v6q0 7-8 11-8-4-8-11V5ZM8 12l3 3 5-6",
  code: "m7 7-5 5 5 5m10-10 5 5-5 5M14 4l-4 16",
  copy: "M9 8h11v13H9zM5 16H3V3h11v2",
  clear: "M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15m-9 5v6m4-6v6",
  upload: "M12 16V3m-5 5 5-5 5 5M4 15v5h16v-5",
  download: "M12 3v13m-5-5 5 5 5-5M4 16v5h16v-5",
  expand: "M3 9V3h6m6 0h6v6M3 15v6h6m6 0h6v-6",
  sliders: "M3 6h3m4 0h11M3 18h11m4 0h3M3 12h10m4 0h4M6 4h4v4H6zm7 6h4v4h-4zm1 6h4v4h-4z",
  spark: "M10 4c0 6-3 9-8 9 5 0 8 3 8 9 0-6 3-9 8-9-5 0-8-3-8-9ZM19 2v6m-3-3h6",
  file: "M5 3h9l5 5v13H5zM14 3v5h5M9 12h6m-6 4h4",
  bolt: "m14 2-11 12h8l-1 8 11-13h-8z",
  check: "m4 12 5 5L20 6",
  close: "m6 6 12 12M6 18 18 6",
  search: "M3 10.5a7.5 7.5 0 1 0 15 0 7.5 7.5 0 0 0-15 0M16 16l5 5",
  database: "M4 6c0-4 16-4 16 0s-16 4-16 0v12c0 4 16 4 16 0V6M4 12c0 4 16 4 16 0",
  pulse: "M2 12h5l3-9 4 18 3-9h5",
  lock: "M5 10h14v11H5zM8 10V7a4 4 0 0 1 8 0v3m-4 5v2",
  save: "M4 3h13l4 4v14H3V3zm3 0v7h9V3M8 21v-7h8v7",
  zip: "M3 6h7l2 2h9v12H3zM12 10v1m0 3v1",
  home: "M3 10l9-7 9 7v11h-7v-7h-4v7H3z",
};

export function Icon({ name, size = 18 }) {
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={paths[name]} /></svg>;
}

export function Tool({ name, label, ...props }) {
  return <button className="tool" aria-label={label} title={label} {...props}><Icon name={name} /></button>;
}

export function Modal({ title, close, children, wide = false, className = "" }) {
  const dialog = useRef(null);
  useLayoutEffect(() => {
    const node = dialog.current;
    node.showModal();
    return () => node.close();
  }, []);
  return <dialog className={wide ? "wide" : className} ref={dialog} aria-label={title} onCancel={close}
    onClick={event => { if (event.target === dialog.current) close(); }}>
    <div className="modal-content">
      <header><h2>{title}</h2><Tool label="关闭" name="close" onClick={close} /></header>
      {children}
    </div>
  </dialog>;
}
