import React, {type ReactNode} from 'react';
import Link from '@docusaurus/Link';
import IconHome from '@theme/Icon/Home';
import useManualHome from '@site/src/hooks/useManualHome';

export default function HomeBreadcrumbItem(): ReactNode {
  const home = useManualHome();
  return (
    <li className="breadcrumbs__item">
      <Link className="breadcrumbs__link" to={home} aria-label="Home page">
        <IconHome style={{width: '1rem', height: '1rem', verticalAlign: 'top'}} />
      </Link>
    </li>
  );
}
