import { Link } from 'react-router-dom';
import { getAppHref, isExternalAppUrl } from '../../config/site';

export function AppLink({ to = '/dashboard', className, children, onClick, ...props }) {
  const href = getAppHref(to);

  if (isExternalAppUrl()) {
    return (
      <a href={href} className={className} onClick={onClick} {...props}>
        {children}
      </a>
    );
  }

  return (
    <Link to={href} className={className} onClick={onClick} {...props}>
      {children}
    </Link>
  );
}
