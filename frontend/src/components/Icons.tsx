import React from "react";

export const PulseLogoIcon: React.FC<{ size?: number }> = ({ size = 28 }) => (
  <svg width={size} height={size} viewBox="0 0 28 28" fill="none" aria-hidden="true">
    <circle cx="14" cy="14" r="14" fill="#00D09C" />
    <path
      d="M6.5 14.5H10.2L12.1 9.8L15.3 18.2L17.4 13.5H21.5"
      stroke="white"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
    />
  </svg>
);

export const EmptyPulseIcon: React.FC = () => (
  <svg width="48" height="48" viewBox="0 0 48 48" fill="none" aria-hidden="true">
    <circle cx="24" cy="24" r="24" fill="#E6F9F3" />
    <path
      d="M14 24.5H18.8L21.3 18.5L25.5 29.5L28.2 23.5H34"
      stroke="#00B386"
      strokeWidth="2.2"
      strokeLinecap="round"
      strokeLinejoin="round"
    />
  </svg>
);

export const DocIcon: React.FC = () => (
  <svg width="14" height="14" viewBox="0 0 16 16" fill="none" aria-hidden="true">
    <path
      d="M4.5 2H9.5L12.5 5V13.5C12.5 13.7761 12.2761 14 12 14H4.5C4.22386 14 4 13.7761 4 13.5V2.5C4 2.22386 4.22386 2 4.5 2Z"
      stroke="currentColor"
      strokeWidth="1.4"
      strokeLinejoin="round"
    />
    <path d="M9.5 2V5H12.5" stroke="currentColor" strokeWidth="1.4" strokeLinejoin="round" />
    <path d="M6 8H10.5M6 10.5H9" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" />
  </svg>
);

export const MailIcon: React.FC = () => (
  <svg width="14" height="14" viewBox="0 0 16 16" fill="none" aria-hidden="true">
    <rect
      x="2"
      y="3.5"
      width="12"
      height="9"
      rx="1.5"
      stroke="currentColor"
      strokeWidth="1.3"
    />
    <path
      d="M2.5 4.5L8 8.5L13.5 4.5"
      stroke="currentColor"
      strokeWidth="1.3"
      strokeLinecap="round"
      strokeLinejoin="round"
    />
  </svg>
);

export const MinusCircleIcon: React.FC = () => (
  <svg width="14" height="14" viewBox="0 0 16 16" fill="none" aria-hidden="true">
    <circle cx="8" cy="8" r="6" stroke="currentColor" strokeWidth="1.3" />
    <path d="M5.5 8H10.5" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" />
  </svg>
);

export const ChevronRightIcon: React.FC<{ size?: number }> = ({ size = 14 }) => (
  <svg width={size} height={size} viewBox="0 0 16 16" fill="none" aria-hidden="true">
    <path
      d="M6 3.5L10.5 8L6 12.5"
      stroke="currentColor"
      strokeWidth="1.5"
      strokeLinecap="round"
      strokeLinejoin="round"
    />
  </svg>
);

export const CloseIcon: React.FC = () => (
  <svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden="true">
    <path
      d="M4 4L12 12M12 4L4 12"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
    />
  </svg>
);

export const AlertCircleIcon: React.FC = () => (
  <svg width="40" height="40" viewBox="0 0 40 40" fill="none" aria-hidden="true">
    <circle cx="20" cy="20" r="16" stroke="#E5482E" strokeWidth="2.2" />
    <path d="M20 12.5V21.5" stroke="#E5482E" strokeWidth="2.4" strokeLinecap="round" />
    <circle cx="20" cy="26.5" r="1.5" fill="#E5482E" />
  </svg>
);

export const RefreshIcon: React.FC = () => (
  <svg width="15" height="15" viewBox="0 0 16 16" fill="none" aria-hidden="true">
    <path
      d="M13.5 8A5.5 5.5 0 1 1 11.8 4.1M13.5 3.5V6.5H10.5"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      strokeLinejoin="round"
    />
  </svg>
);

export const CalendarXIcon: React.FC = () => (
  <svg width="36" height="36" viewBox="0 0 36 36" fill="none" aria-hidden="true">
    <rect x="6" y="8" width="24" height="21" rx="3" stroke="#6B7280" strokeWidth="2" />
    <path d="M6 14.5H30" stroke="#6B7280" strokeWidth="2" />
    <path d="M12.5 5.5V10M23.5 5.5V10" stroke="#6B7280" strokeWidth="2" strokeLinecap="round" />
    <path
      d="M15.5 19.5L20.5 24.5M20.5 19.5L15.5 24.5"
      stroke="#6B7280"
      strokeWidth="2"
      strokeLinecap="round"
    />
  </svg>
);

export const TrendEmptyIcon: React.FC = () => (
  <svg width="26" height="26" viewBox="0 0 24 24" fill="none" aria-hidden="true">
    <path
      d="M4 16L9.5 10.5L13.5 14.5L20 8"
      stroke="#9CA3AF"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
    />
    <path
      d="M16 8H20V12"
      stroke="#9CA3AF"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
    />
  </svg>
);
