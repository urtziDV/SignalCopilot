import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { Check, ChevronDown, Search, X } from 'lucide-react';

export interface SearchableOption {
  value: string;
  label: string;
  sublabel?: string;
  keywords?: string;
}

interface SearchableSelectProps {
  options: SearchableOption[];
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  searchPlaceholder?: string;
  className?: string;
  buttonClassName?: string;
  menuAlign?: 'left' | 'right';
  menuWidthClass?: string;
  disabled?: boolean;
  emptyText?: string;
  ariaLabel?: string;
  prefix?: React.ReactNode;
}

function normalize(text: string): string {
  return text
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase();
}

export function SearchableSelect({
  options,
  value,
  onChange,
  placeholder = 'Seleccionar...',
  searchPlaceholder = 'Buscar...',
  className = '',
  buttonClassName = '',
  menuAlign = 'left',
  menuWidthClass = '',
  disabled = false,
  emptyText = 'Sin coincidencias',
  ariaLabel,
  prefix,
}: SearchableSelectProps) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const [activeIndex, setActiveIndex] = useState(0);
  const [menuStyle, setMenuStyle] = useState<React.CSSProperties>({
    position: 'fixed',
    top: 0,
    left: 0,
    visibility: 'hidden',
    zIndex: 9999,
  });

  const triggerRef = useRef<HTMLButtonElement | null>(null);
  const menuRef = useRef<HTMLDivElement | null>(null);
  const listRef = useRef<HTMLDivElement | null>(null);
  const inputRef = useRef<HTMLInputElement | null>(null);
  const optionRefs = useRef<Array<HTMLButtonElement | null>>([]);

  const selected = useMemo(
    () => options.find((o) => o.value === value) ?? null,
    [options, value],
  );

  const filtered = useMemo(() => {
    const q = normalize(query.trim());
    if (!q) return options;
    return options.filter((o) => {
      const hay = normalize([o.label, o.sublabel || '', o.keywords || ''].join(' '));
      return hay.includes(q);
    });
  }, [options, query]);

  const filteredRef = useRef(filtered);
  filteredRef.current = filtered;
  const scrollOnNextRenderRef = useRef(false);

  const computeMenuStyle = useCallback((): React.CSSProperties => {
    const btn = triggerRef.current;
    if (!btn) {
      return { position: 'fixed', top: 0, left: 0, visibility: 'hidden', zIndex: 9999 };
    }
    const rect = btn.getBoundingClientRect();
    const menuEl = menuRef.current;
    const menuWidth = menuEl?.offsetWidth || Math.max(rect.width, 180);
    const spaceBelow = window.innerHeight - rect.bottom;
    const spaceAbove = rect.top;
    const flipUp = spaceBelow < 240 && spaceAbove > spaceBelow;
    const maxHeight = Math.max(140, Math.min(320, (flipUp ? spaceAbove : spaceBelow) - 16));

    let left = menuAlign === 'right' ? rect.right - menuWidth : rect.left;
    const maxLeft = window.innerWidth - menuWidth - 8;
    if (left > maxLeft) left = maxLeft;
    if (left < 8) left = 8;

    const style: React.CSSProperties = {
      position: 'fixed',
      left,
      minWidth: Math.max(rect.width, 140),
      maxWidth: window.innerWidth - 16,
      maxHeight,
      zIndex: 9999,
    };

    if (flipUp) {
      style.bottom = window.innerHeight - rect.top + 4;
    } else {
      style.top = rect.bottom + 4;
    }
    return style;
  }, [menuAlign]);

  const updatePosition = useCallback(() => {
    setMenuStyle(computeMenuStyle());
  }, [computeMenuStyle]);

  useLayoutEffect(() => {
    if (open) {
      updatePosition();
    }
  }, [open, filtered.length, updatePosition]);

  useEffect(() => {
    if (!open) return;
    const focusTimer = window.setTimeout(() => {
      inputRef.current?.focus({ preventScroll: true });
      updatePosition();
    }, 10);

    const onDocMouseDown = (e: MouseEvent) => {
      const target = e.target as Node;
      if (triggerRef.current?.contains(target) || menuRef.current?.contains(target)) {
        return;
      }
      setOpen(false);
      setQuery('');
    };

    const onScroll = (e: Event) => {
      if (menuRef.current && e.target instanceof Node && menuRef.current.contains(e.target)) {
        return;
      }
      updatePosition();
    };

    const onResize = () => updatePosition();

    document.addEventListener('mousedown', onDocMouseDown);
    window.addEventListener('scroll', onScroll, true);
    window.addEventListener('resize', onResize);
    return () => {
      window.clearTimeout(focusTimer);
      document.removeEventListener('mousedown', onDocMouseDown);
      window.removeEventListener('scroll', onScroll, true);
      window.removeEventListener('resize', onResize);
    };
  }, [open, updatePosition]);

  useEffect(() => {
    if (open) {
      const idx = filteredRef.current.findIndex((o) => o.value === value);
      setActiveIndex(idx >= 0 ? idx : 0);
      scrollOnNextRenderRef.current = true;
    }
  }, [open, query, value]);

  useEffect(() => {
    if (open && filtered.length > 0 && activeIndex >= filtered.length) {
      setActiveIndex(filtered.length - 1);
    }
  }, [open, filtered.length, activeIndex]);

  useEffect(() => {
    if (!open || !scrollOnNextRenderRef.current) return;
    scrollOnNextRenderRef.current = false;
    const list = listRef.current;
    const el = optionRefs.current[activeIndex];
    if (!list || !el) return;
    const elTop = el.offsetTop;
    const elBottom = elTop + el.offsetHeight;
    if (elTop < list.scrollTop) {
      list.scrollTop = elTop;
    } else if (elBottom > list.scrollTop + list.clientHeight) {
      list.scrollTop = elBottom - list.clientHeight;
    }
  }, [activeIndex, open]);

  const handleSelect = (val: string) => {
    onChange(val);
    setOpen(false);
    setQuery('');
    triggerRef.current?.focus({ preventScroll: true });
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Escape') {
      e.preventDefault();
      e.stopPropagation();
      setOpen(false);
      setQuery('');
      triggerRef.current?.focus({ preventScroll: true });
    } else if (e.key === 'ArrowDown') {
      e.preventDefault();
      if (filtered.length > 0) {
        scrollOnNextRenderRef.current = true;
        setActiveIndex((i) => (i + 1) % filtered.length);
      }
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      if (filtered.length > 0) {
        scrollOnNextRenderRef.current = true;
        setActiveIndex((i) => (i - 1 + filtered.length) % filtered.length);
      }
    } else if (e.key === 'Enter') {
      e.preventDefault();
      const opt = filtered[activeIndex];
      if (opt) handleSelect(opt.value);
    }
  };

  return (
    <div className={`relative ${className}`}>
      <button
        ref={triggerRef}
        type="button"
        disabled={disabled}
        aria-label={ariaLabel}
        aria-haspopup="listbox"
        aria-expanded={open}
        onClick={() => {
          if (disabled) return;
          setOpen((prev) => {
            if (prev) {
              setQuery('');
              return false;
            }
            setMenuStyle(computeMenuStyle());
            return true;
          });
        }}
        className={`w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-left text-sm text-slate-100 hover:border-amber-500/60 focus:border-amber-500 focus:outline-none disabled:opacity-50 disabled:cursor-not-allowed flex items-center justify-between gap-2 transition ${buttonClassName}`}
      >
        <span className="flex min-w-0 flex-1 items-center gap-2">
          {prefix && <span className="shrink-0">{prefix}</span>}
          <span className={`min-w-0 flex-1 truncate ${selected ? '' : 'text-slate-400'}`}>
            {selected ? selected.label : placeholder}
          </span>
        </span>
        <ChevronDown
          className={`h-4 w-4 shrink-0 text-slate-400 transition-transform ${open ? 'rotate-180' : ''}`}
        />
      </button>

      {open &&
        createPortal(
          <div
            ref={menuRef}
            style={menuStyle}
            onKeyDown={handleKeyDown}
            role="listbox"
            className={`flex flex-col rounded-xl border border-slate-700 bg-slate-900 shadow-2xl overflow-hidden ${menuWidthClass}`}
          >
            <div className="p-2 border-b border-slate-800 bg-slate-950/70 shrink-0">
              <div className="relative">
                <Search className="h-3.5 w-3.5 text-slate-400 absolute left-2.5 top-1/2 -translate-y-1/2 pointer-events-none" />
                <input
                  ref={inputRef}
                  type="text"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder={searchPlaceholder}
                  className="w-full min-h-[34px] rounded-lg border border-slate-700 bg-slate-900 pl-8 pr-7 text-xs text-white placeholder:text-slate-500 focus:border-amber-500 focus:outline-none"
                />
                {query && (
                  <button
                    type="button"
                    onClick={() => {
                      setQuery('');
                      inputRef.current?.focus({ preventScroll: true });
                    }}
                    title="Limpiar búsqueda"
                    className="absolute right-2 top-1/2 -translate-y-1/2 text-slate-400 hover:text-white"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                )}
              </div>
            </div>

            <div ref={listRef} className="relative flex-1 min-h-0 overflow-y-auto divide-y divide-slate-800/70">
              {filtered.length === 0 ? (
                <div className="px-3 py-4 text-center text-xs text-slate-400">
                  {emptyText}
                  {query ? ` («${query}»)` : ''}
                </div>
              ) : (
                filtered.map((opt, idx) => {
                  const isSelected = opt.value === value;
                  const isActive = idx === activeIndex;
                  return (
                    <button
                      key={`${opt.value}-${idx}`}
                      ref={(el) => {
                        optionRefs.current[idx] = el;
                      }}
                      type="button"
                      role="option"
                      aria-selected={isSelected}
                      onMouseEnter={() => setActiveIndex(idx)}
                      onClick={() => handleSelect(opt.value)}
                      className={`w-full text-left px-3 py-2 text-xs transition flex items-start justify-between gap-2 ${
                        isSelected
                          ? 'bg-amber-500/20 border-l-4 border-amber-400 text-white'
                          : isActive
                            ? 'bg-slate-800/50 text-white'
                            : 'text-slate-100 hover:bg-slate-800/50'
                      }`}
                    >
                      <div className="min-w-0 flex-1">
                        <div className={`truncate ${isSelected ? 'font-bold text-white' : 'font-medium'}`}>
                          {opt.label}
                        </div>
                        {opt.sublabel && (
                          <div className="text-[11px] text-slate-400 truncate mt-0.5">
                            {opt.sublabel}
                          </div>
                        )}
                      </div>
                      {isSelected && <Check className="h-3.5 w-3.5 shrink-0 text-amber-400 mt-0.5" />}
                    </button>
                  );
                })
              )}
            </div>

            {options.length > 5 && (
              <div className="px-3 py-1.5 border-t border-slate-800 bg-slate-950/70 flex items-center justify-between text-[10px] font-semibold uppercase tracking-wide text-slate-400 shrink-0">
                <span>
                  Mostrando {filtered.length} de {options.length}
                </span>
                <span>ESC</span>
              </div>
            )}
          </div>,
          document.body,
        )}
    </div>
  );
}
