import { useEffect, useId, useRef, useState } from 'react';
import './SmartBinSelect.css';

export default function SmartBinSelect({
  id,
  value,
  onChange,
  placeholder,
  options = [],
  disabled = false,
}) {
  const [open, setOpen] = useState(false);

  const [previousDisabled, setPreviousDisabled] =
    useState(disabled);

  if (previousDisabled !== disabled) {
    setPreviousDisabled(disabled);

    if (disabled) {
      setOpen(false);
    }
  }
  const [placement, setPlacement] = useState('bottom');
  const [menuHeight, setMenuHeight] = useState(275);

  const [activeIndex, setActiveIndex] = useState(0);
  const rootRef = useRef(null);
  const listId = useId();
  const selectedIndex = options.findIndex(
    (option) => String(option.value) === String(value)
  );
  const selected = options[selectedIndex];
  const hasOptions = options.length > 0;

  useEffect(() => {
    if (!open) return;

    function handleOutside(event) {
      if (!rootRef.current?.contains(event.target)) {
        setOpen(false);
      }
    }

    document.addEventListener('pointerdown', handleOutside);
    return () => document.removeEventListener('pointerdown', handleOutside);
  }, [open]);

  useEffect(() => {
    if (!open) return;

    function updatePlacement() {
      const trigger = rootRef.current?.querySelector(
        '.sb-select-trigger'
      );

      if (!trigger) return;

      const rect = trigger.getBoundingClientRect();

      const mobile = window.matchMedia(
        '(max-width: 700px)'
      ).matches;

      const main = trigger.closest('.main-area');
      const mainRect = main?.getBoundingClientRect();

      const nav = document.querySelector(
        '.mobile-bottom-nav'
      );

      let top = 0;
      let bottom = window.innerHeight;

      if (!mobile && mainRect) {
        top = Math.max(top, mainRect.top);
        bottom = Math.min(bottom, mainRect.bottom);
      }

      if (mobile && nav && nav.getClientRects().length) {
        bottom = Math.min(
          bottom,
          nav.getBoundingClientRect().top
        );
      }

      const below = Math.max(
        0, bottom - rect.bottom - 16
      );

      const above = Math.max(
        0, rect.top - top - 16
      );

      const preferred = mobile ? 230 : 275;

      const opensUp =
        below < preferred && above > below;

      setPlacement(opensUp ? 'top' : 'bottom');

      setMenuHeight(
        Math.min(
          preferred,
          opensUp ? above : below
        )
      );
    }

    function handlePageScroll(event) {
      if (!rootRef.current?.contains(event.target)) {
        setOpen(false);
      }
    }

    updatePlacement();

    window.addEventListener('resize', updatePlacement);
    window.addEventListener(
      'scroll', handlePageScroll, true
    );

    return () => {
      window.removeEventListener(
        'resize', updatePlacement
      );

      window.removeEventListener(
        'scroll', handlePageScroll, true
      );
    };
  }, [open]);

  useEffect(() => {
    if (!open) return;

    const menu = rootRef.current?.querySelector(
      '.sb-select-menu'
    );

    const active = rootRef.current?.querySelector(
      `[data-option-index="${activeIndex}"]`
    );

    if (!menu || !active) return;

    const menuRect = menu.getBoundingClientRect();
    const activeRect = active.getBoundingClientRect();

    if (activeRect.top < menuRect.top) {
      menu.scrollTop -= menuRect.top - activeRect.top;
    } else if (activeRect.bottom > menuRect.bottom) {
      menu.scrollTop += activeRect.bottom - menuRect.bottom;
    }
  }, [open, activeIndex, placement, menuHeight]);

  function toggle() {
    if (disabled || !hasOptions) return;
    setActiveIndex(selectedIndex >= 0 ? selectedIndex : 0);
    setOpen((previous) => !previous);
  }

  function choose(index) {
    if (disabled) return;
    const option = options[index];
    if (!option) return;
    onChange(String(option.value));
    setOpen(false);
    rootRef.current?.querySelector('.sb-select-trigger')?.focus();
  }

  function handleKeyDown(event) {
    if (event.key === 'Escape') {
      if (open) {
        event.preventDefault();
        setOpen(false);
      }
      return;
    }

    if (disabled || !hasOptions) return;

    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault();
      if (!open) {
        setActiveIndex(selectedIndex >= 0 ? selectedIndex : 0);
        setOpen(true);
      } else {
        setActiveIndex((index) =>
          event.key === 'ArrowDown'
            ? (index + 1) % options.length
            : (index - 1 + options.length) % options.length
        );
      }
    } else if (open && event.key === 'Home') {
      event.preventDefault();
      setActiveIndex(0);
    } else if (open && event.key === 'End') {
      event.preventDefault();
      setActiveIndex(options.length - 1);
    } else if (open && (event.key === 'Enter' || event.key === ' ')) {
      event.preventDefault();
      choose(activeIndex);
    }
  }

  return (
    <div className="sb-select" ref={rootRef}>
      <button
        id={id}
        type="button"
        className={`sb-select-trigger ${open ? 'is-open' : ''}`}
        role="combobox"
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-controls={listId}
        aria-activedescendant={open ? `${listId}-${activeIndex}` : undefined}
        disabled={disabled || !hasOptions}
        onClick={toggle}
        onKeyDown={handleKeyDown}
      >
        <span className={selected ? '' : 'sb-select-placeholder'}>
          {selected?.label || (hasOptions ? placeholder : 'Memuat pilihan...')}
        </span>
        <span className={`sb-select-chevron ${open ? 'is-open' : ''}`} aria-hidden="true">
          ▾
        </span>
      </button>

      {open && !disabled && (
        <div
          id={listId}
          className={`sb-select-menu ${
            placement === 'top' ? 'opens-up' : ''
          }`}
          style={{ maxHeight: menuHeight }}
          role="listbox"
        >
          {options.map((option, index) => {
            const isSelected = String(option.value) === String(value);
            return (
              <div
                key={String(option.value)}
                id={`${listId}-${index}`}
                role="option"
                aria-selected={isSelected}
                data-option-index={index}
                className={`sb-select-option ${
                  isSelected ? 'is-selected' : ''
                } ${activeIndex === index ? 'is-active' : ''}`}
                onPointerMove={() => setActiveIndex(index)}
                onClick={() => choose(index)}
              >
                <span>{option.label}</span>
                {isSelected && <span className="sb-select-check" aria-hidden="true">✓</span>}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
