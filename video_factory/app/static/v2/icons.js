/* Brand SVG Icons & Banner Gradients for Multi-Platform Channels */

const SVGS = {
  youtube: `<svg viewBox="0 0 24 24" fill="none"><rect x="1.5" y="4" width="21" height="16" rx="4.5" fill="#FF0033"/><path d="M10 8.85L15.6 12L10 15.15V8.85Z" fill="#fff"/></svg>`,
  facebook: `<svg viewBox="0 0 24 24" fill="none"><circle cx="12" cy="12" r="10.5" fill="#1877F2"/><path d="M15.3 15.1L15.75 12.2H12.95V10.3C12.95 9.5 13.34 8.73 14.6 8.73H15.88V6.26C15.88 6.26 14.72 6.06 13.62 6.06C11.31 6.06 9.8 7.46 9.8 10V12.2H7.24V15.1H9.8V22.25C10.32 22.33 10.85 22.38 11.38 22.38C11.91 22.38 12.44 22.33 12.95 22.25V15.1H15.3Z" fill="#fff"/></svg>`,
  tiktok: `<svg viewBox="0 0 24 24" fill="none"><rect x="1.5" y="1.5" width="21" height="21" rx="6" fill="#0B0F17" stroke="#28334A"/><path d="M15.9 6.2C16.55 7.22 17.64 7.9 18.9 7.98V10.42C17.71 10.39 16.59 10.02 15.65 9.38V14.12C15.65 16.73 13.53 18.85 10.92 18.85C8.31 18.85 6.2 16.73 6.2 14.12C6.2 11.51 8.31 9.4 10.92 9.4C11.2 9.4 11.47 9.43 11.73 9.48V12.03C11.48 11.94 11.21 11.9 10.92 11.9C9.7 11.9 8.7 12.9 8.7 14.12C8.7 15.35 9.7 16.35 10.92 16.35C12.15 16.35 13.15 15.35 13.15 14.12V5.15H15.66C15.69 5.52 15.77 5.87 15.9 6.2Z" fill="#00F2EA"/><path d="M15.2 5.65V13.72C15.2 16.12 13.25 18.05 10.85 18.05C9.5 18.05 8.3 17.44 7.5 16.48C8.33 17.62 9.67 18.35 11.18 18.35C13.68 18.35 15.7 16.33 15.7 13.83V9.1C16.64 9.74 17.76 10.1 18.95 10.14V7.95C17.45 7.82 16.16 6.92 15.58 5.65H15.2Z" fill="#FF0050"/></svg>`,
  spotify: `<svg viewBox="0 0 24 24" fill="none"><circle cx="12" cy="12" r="10.5" fill="#1DB954"/><path d="M16.85 10.65C13.9 8.9 9.05 8.73 6.24 9.58C5.79 9.72 5.31 9.46 5.18 9.01C5.04 8.56 5.3 8.08 5.75 7.95C8.98 6.97 14.34 7.16 17.73 9.18C18.13 9.42 18.27 9.94 18.03 10.34C17.79 10.74 17.26 10.89 16.85 10.65ZM16.66 13.43C16.45 13.77 16.01 13.88 15.67 13.67C13.21 12.16 9.47 11.72 6.56 12.6C6.18 12.72 5.78 12.5 5.67 12.13C5.55 11.75 5.77 11.35 6.14 11.24C9.46 10.23 13.59 10.72 16.42 12.46C16.76 12.67 16.87 13.1 16.66 13.43ZM15.53 16.09C15.37 16.36 15.02 16.45 14.75 16.28C12.61 14.97 9.91 14.68 6.73 15.4C6.42 15.48 6.12 15.28 6.05 14.98C5.97 14.67 6.17 14.37 6.47 14.3C9.95 13.5 12.94 13.84 15.34 15.31C15.61 15.47 15.7 15.82 15.53 16.09Z" fill="#08110B"/></svg>`,
  apple_music: `<svg viewBox="0 0 24 24" fill="none"><rect x="1.5" y="1.5" width="21" height="21" rx="5.5" fill="url(#apGrad)"/><circle cx="12" cy="10.3" r="2" fill="#fff"/><path d="M10.55 14.1C10.8 13.45 11.35 13.1 12 13.1C12.65 13.1 13.2 13.45 13.45 14.1L14.35 18.6C14.48 19.25 13.98 19.85 13.32 19.85H10.68C10.02 19.85 9.52 19.25 9.65 18.6L10.55 14.1Z" fill="#fff"/><path d="M7.5 13.9C6.65 12.92 6.15 11.65 6.15 10.25C6.15 7.02 8.77 4.4 12 4.4C15.23 4.4 17.85 7.02 17.85 10.25C17.85 11.65 17.35 12.92 16.5 13.9" stroke="#fff" stroke-width="1.65" stroke-linecap="round"/><defs><linearGradient id="apGrad" x1="2" y1="2" x2="22" y2="22" gradientUnits="userSpaceOnUse"><stop stop-color="#FF5E7E"/><stop offset="1" stop-color="#D71440"/></linearGradient></defs></svg>`,
  instagram: `<svg viewBox="0 0 24 24" fill="none"><rect x="1.5" y="1.5" width="21" height="21" rx="6" fill="url(#igGrad)"/><rect x="5.7" y="5.7" width="12.6" height="12.6" rx="3.8" stroke="#fff" stroke-width="1.7"/><circle cx="12" cy="12" r="3" stroke="#fff" stroke-width="1.7"/><circle cx="15.8" cy="8.2" r="1" fill="#fff"/><defs><linearGradient id="igGrad" x1="2" y1="22" x2="22" y2="2" gradientUnits="userSpaceOnUse"><stop stop-color="#F58529"/><stop offset="0.5" stop-color="#DD2A7B"/><stop offset="1" stop-color="#8134AF"/></linearGradient></defs></svg>`,
  x: `<svg viewBox="0 0 24 24" fill="none"><rect x="1.5" y="1.5" width="21" height="21" rx="5.5" fill="#0F1419" stroke="#2F3947"/><path d="M13.54 10.89L18.23 5.5H17.12L13.04 10.18L9.79 5.5H6.05L10.97 12.59L6.05 18.24H7.16L11.46 13.3L14.9 18.24H18.64L13.54 10.89ZM12.02 12.65L11.52 11.95L7.56 6.33H9.27L12.46 10.86L12.96 11.56L17.12 17.45H15.41L12.02 12.65Z" fill="#E7E9EA"/></svg>`,
};

const BANNER_GRADIENTS = {
  youtube: "linear-gradient(125deg, rgba(255, 0, 51, 0.34), rgba(17, 21, 32, 0.92) 68%), radial-gradient(circle at 85% 20%, rgba(255, 92, 92, 0.25), transparent 55%)",
  facebook: "linear-gradient(125deg, rgba(24, 119, 242, 0.36), rgba(17, 21, 32, 0.92) 68%), radial-gradient(circle at 85% 20%, rgba(56, 189, 248, 0.24), transparent 55%)",
  tiktok: "linear-gradient(125deg, rgba(0, 242, 234, 0.26), rgba(255, 0, 80, 0.24) 48%, rgba(17, 21, 32, 0.94) 85%)",
  spotify: "linear-gradient(125deg, rgba(29, 185, 84, 0.34), rgba(17, 21, 32, 0.92) 70%), radial-gradient(circle at 85% 25%, rgba(74, 222, 128, 0.2), transparent 55%)",
  apple_music: "linear-gradient(125deg, rgba(250, 36, 60, 0.35), rgba(139, 92, 246, 0.22) 55%, rgba(17, 21, 32, 0.94) 85%)",
  instagram: "linear-gradient(125deg, rgba(245, 133, 41, 0.3), rgba(221, 42, 123, 0.32) 48%, rgba(129, 52, 175, 0.3) 85%)",
  x: "linear-gradient(125deg, rgba(100, 116, 139, 0.28), rgba(15, 20, 25, 0.95) 70%)",
};

let _uid = 0;

export function platIcon(pid, size = 18) {
  let svg = SVGS[pid] || `<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="9" fill="#6366f1"/></svg>`;
  if (svg.includes("apGrad") || svg.includes("igGrad")) {
    const u = ++_uid;
    svg = svg.replaceAll("apGrad", `apGrad_${u}`).replaceAll("igGrad", `igGrad_${u}`);
  }
  return `<span class="plat-ico" style="width:${size}px;height:${size}px">${svg}</span>`;
}

export function platBannerBg(pid) {
  return BANNER_GRADIENTS[pid] || BANNER_GRADIENTS.youtube;
}
