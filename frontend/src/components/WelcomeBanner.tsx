'use client'

import { useState } from 'react'
import { X, Play } from 'lucide-react'

interface WelcomeBannerProps {
  onStartTour: () => void
  onDismiss: () => void
}

export default function WelcomeBanner({ onStartTour, onDismiss }: WelcomeBannerProps) {
  const [isVisible, setIsVisible] = useState(true)

  const handleDismiss = () => {
    setIsVisible(false)
    onDismiss()
  }

  const handleStartTour = () => {
    setIsVisible(false)
    onStartTour()
  }

  if (!isVisible) return null

  return (
    <div className="bg-gradient-to-r from-blue-600 to-purple-600 border border-blue-500 rounded-lg p-3 sm:p-4 mx-2 sm:mx-4 my-2 relative shadow-lg">
      <button
        onClick={handleDismiss}
        className="absolute top-2 right-2 text-white/70 hover:text-white transition-colors"
      >
        <X size={16} />
      </button>
      
      <div className="flex flex-col sm:flex-row items-start sm:items-center space-y-3 sm:space-y-0 sm:space-x-4">
        <div className="w-10 h-10 sm:w-12 sm:h-12 bg-white/20 rounded-lg flex items-center justify-center">
          <span className="text-xl sm:text-2xl">👋</span>
        </div>
        
        <div className="flex-1 pr-6 sm:pr-0">
          <h3 className="text-white font-bold text-base sm:text-lg font-mono">
            Welcome to WireViz Editor!
          </h3>
          <p className="text-blue-100 text-xs sm:text-sm mt-1 font-medium">
            Create professional wiring diagrams with AI assistance. New to the tool?
          </p>
        </div>
        
        <button
          onClick={handleStartTour}
          className="flex items-center space-x-2 bg-white text-blue-600 px-3 sm:px-4 py-2 rounded-lg hover:bg-blue-50 transition-colors font-medium text-sm"
        >
          <Play size={14} />
          <span>Take Tour</span>
        </button>
      </div>
    </div>
  )
}