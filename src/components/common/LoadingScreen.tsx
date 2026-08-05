import { Loader } from '@/components/feedback/Loader'

interface LoadingScreenProps {
  readonly label?: string
}

export function LoadingScreen({ label = 'Loading' }: LoadingScreenProps) {
  return <Loader label={label} className="h-full" />
}
