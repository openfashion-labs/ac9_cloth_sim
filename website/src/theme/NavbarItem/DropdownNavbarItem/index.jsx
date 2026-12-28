import React from 'react';
import useDocusaurusContext from '@docusaurus/useDocusaurusContext';
import IconLanguage from '@theme/Icon/Language';
import OriginalDropdown from '@theme-original/NavbarItem/DropdownNavbarItem';

export default function DropdownNavbarItem(props) {
  const {i18n: {currentLocale, localeConfigs}} = useDocusaurusContext();

  if (props.mobile || props.className !== 'manual-language-dropdown') {
    return <OriginalDropdown {...props} />;
  }

  const label = (
    <>
      <IconLanguage style={{verticalAlign: 'text-bottom', marginInlineEnd: 5}} />
      Language: {localeConfigs[currentLocale].label}
    </>
  );
  return <OriginalDropdown {...props} label={label} />;
}
