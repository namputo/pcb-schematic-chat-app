'use client'

import { useState, useEffect } from 'react'
import { X, ArrowRight, ArrowLeft } from 'lucide-react'

interface TourStep {
  target: string
  title: string
  content: string
  position: 'top' | 'bottom' | 'left' | 'right'
}

interface TourProps {
  isVisible: boolean
  onComplete: () => void
  onSkip: () => void
}

const tourSteps: TourStep[] = [
  {
    target: '.chat-interface',
    title: '🤖 AI Assistant',
    content: 'Start here! Describe what wiring diagram you need in plain English. For example: "Create a USB cable connection" or "Wire a power harness".',
    position: 'right'
  },
  {
    target: '.model-selector',
    title: '⚡ AI Model Selection',
    content: 'Choose your AI model here. Different models have different strengths - Groq models are fast and efficient.',
    position: 'bottom'
  },
  {
    target: '.yaml-editor',
    title: '📝 YAML Editor',
    content: 'Your WireViz YAML code appears here. You can edit it directly or let the AI modify it through chat.',
    position: 'left'
  },
  {
    target: '.editor-controls',
    title: '🛠️ Editor Tools',
    content: 'Save, load, undo/redo, and manage your wiring diagram files. The save button glows when changes are made.',
    position: 'bottom'
  },
  {
    target: '.generate-button',
    title: '🎯 Generate Diagram',
    content: 'Click here to convert your YAML into a visual wiring diagram. This creates SVG images of your connections.',
    position: 'bottom'
  }
]

export default function Tour({ isVisible, onComplete, onSkip }: TourProps) {
  const [currentStep, setCurrentStep] = useState(0)
  const [highlightedElement, setHighlightedElement] = useState<HTMLElement | null>(null)

  useEffect(() => {
    if (!isVisible) return

    const targetSelector = tourSteps[currentStep]?.target
    if (targetSelector) {
      // For mobile layout, we need to switch to the appropriate tab first
      const isMobile = window.innerWidth < 1024
      if (isMobile) {
        // Map tour steps to mobile tabs
        const stepToTab = {
          0: 'chat', // chat-interface
          1: 'chat', // model-selector (in chat area)
          2: 'editor', // yaml-editor
          3: 'editor', // editor-controls
          4: 'editor'  // generate-button
        }
        const requiredTab = stepToTab[currentStep as keyof typeof stepToTab]
        if (requiredTab) {
          // Trigger mobile tab switch
          const tabButton = document.querySelector(`[data-mobile-tab="${requiredTab}"]`) as HTMLElement
          if (tabButton) {
            tabButton.click()
            // Wait for tab switch to complete before highlighting
            setTimeout(() => {
              const element = document.querySelector(targetSelector) as HTMLElement
              if (element) {
                setHighlightedElement(element)
                element.scrollIntoView({ behavior: 'smooth', block: 'center' })
              }
            }, 300)
            return
          }
        }
      }
      
      // Desktop behavior (original)
      const element = document.querySelector(targetSelector) as HTMLElement
      if (element) {
        setHighlightedElement(element)
        element.scrollIntoView({ behavior: 'smooth', block: 'center' })
      }
    }
  }, [currentStep, isVisible])

  const nextStep = () => {
    if (currentStep < tourSteps.length - 1) {
      setCurrentStep(currentStep + 1)
    } else {
      onComplete()
    }
  }

  const prevStep = () => {
    if (currentStep > 0) {
      setCurrentStep(currentStep - 1)
    }
  }

  const getTooltipPosition = (element: HTMLElement | null, position: string) => {
    if (!element) return { top: '50%', left: '50%' }
    
    const rect = element.getBoundingClientRect()
    const scrollTop = window.pageYOffset || document.documentElement.scrollTop
    const viewportWidth = window.innerWidth
    const viewportHeight = window.innerHeight
    const isMobile = viewportWidth < 1024 // lg breakpoint
    const tooltipWidth = isMobile ? 320 : 384 // Smaller on mobile
    const tooltipHeight = 200 // estimated tooltip height
    
    let positioning = {
      top: 0,
      left: 0,
      transform: 'translate(-50%, 0%)'
    }
    
    switch (position) {
      case 'top':
        positioning = {
          top: rect.top + scrollTop - 10,
          left: rect.left + rect.width / 2,
          transform: 'translate(-50%, -100%)'
        }
        // Check if tooltip would go above viewport
        if (rect.top - tooltipHeight < 0) {
          // Switch to bottom
          positioning = {
            top: rect.bottom + scrollTop + 10,
            left: rect.left + rect.width / 2,
            transform: 'translate(-50%, 0%)'
          }
        }
        break
      case 'bottom':
        positioning = {
          top: rect.bottom + scrollTop + 10,
          left: rect.left + rect.width / 2,
          transform: 'translate(-50%, 0%)'
        }
        // Check if tooltip would go below viewport
        if (rect.bottom + tooltipHeight > viewportHeight) {
          // Switch to top
          positioning = {
            top: rect.top + scrollTop - 10,
            left: rect.left + rect.width / 2,
            transform: 'translate(-50%, -100%)'
          }
        }
        break
      case 'left':
        positioning = {
          top: rect.top + scrollTop + rect.height / 2,
          left: rect.left - 10,
          transform: 'translate(-100%, -50%)'
        }
        // Check if tooltip would go off left edge
        if (rect.left - tooltipWidth < 0) {
          // Switch to right
          positioning = {
            top: rect.top + scrollTop + rect.height / 2,
            left: rect.right + 10,
            transform: 'translate(0%, -50%)'
          }
        }
        break
      case 'right':
        positioning = {
          top: rect.top + scrollTop + rect.height / 2,
          left: rect.right + 10,
          transform: 'translate(0%, -50%)'
        }
        // Check if tooltip would go off right edge
        if (rect.right + tooltipWidth > viewportWidth) {
          // Switch to left
          positioning = {
            top: rect.top + scrollTop + rect.height / 2,
            left: rect.left - 10,
            transform: 'translate(-100%, -50%)'
          }
        }
        break
      default:
        positioning = {
          top: rect.bottom + scrollTop + 10,
          left: rect.left + rect.width / 2,
          transform: 'translate(-50%, 0%)'
        }
    }
    
    // Final safety check - ensure tooltip stays within viewport bounds
    const margin = isMobile ? 8 : 10
    const leftBound = Math.max(margin, Math.min(positioning.left, viewportWidth - tooltipWidth - margin))
    
    // On mobile, prefer bottom positioning to avoid keyboard issues
    if (isMobile && position !== 'bottom') {
      positioning = {
        top: rect.bottom + scrollTop + margin,
        left: rect.left + rect.width / 2,
        transform: 'translate(-50%, 0%)'
      }
    }
    
    return {
      ...positioning,
      left: leftBound
    }
  }

  if (!isVisible) return null

  const currentTourStep = tourSteps[currentStep]
  const tooltipStyle = getTooltipPosition(highlightedElement, currentTourStep?.position)

  return (
    <div className="fixed inset-0 z-[9999]">
      {/* Overlay */}
      <div className="absolute inset-0 bg-black/60 backdrop-blur-sm" />
      
      {/* Highlight spotlight */}
      {highlightedElement && (
        <div
          className="absolute rounded-lg ring-4 ring-blue-400/60 ring-offset-4 ring-offset-black/60 bg-transparent pointer-events-none transition-all duration-500"
          style={{
            top: highlightedElement.getBoundingClientRect().top + window.pageYOffset - 8,
            left: highlightedElement.getBoundingClientRect().left - 8,
            width: highlightedElement.getBoundingClientRect().width + 16,
            height: highlightedElement.getBoundingClientRect().height + 16,
          }}
        />
      )}

      {/* Tooltip */}
      <div
        className="absolute z-[10000] bg-gray-800 border border-gray-600 rounded-lg shadow-2xl max-w-xs sm:max-w-sm p-3 sm:p-4 mx-2 sm:mx-0"
        style={tooltipStyle}
      >
        {/* Skip button */}
        <button
          onClick={onSkip}
          className="absolute -top-2 -right-2 w-6 h-6 bg-gray-700 hover:bg-gray-600 rounded-full flex items-center justify-center text-gray-300 hover:text-white transition-colors"
        >
          <X size={14} />
        </button>

        {/* Content */}
        <div className="text-white">
          <h3 className="text-base sm:text-lg font-bold mb-2 font-mono">
            {currentTourStep?.title}
          </h3>
          <p className="text-gray-300 text-xs sm:text-sm leading-relaxed mb-3 sm:mb-4">
            {currentTourStep?.content}
          </p>
          
          {/* Progress */}
          <div className="flex items-center justify-between">
            <div className="flex space-x-1">
              {tourSteps.map((_, index) => (
                <div
                  key={index}
                  className={`w-2 h-2 rounded-full transition-colors ${
                    index === currentStep 
                      ? 'bg-blue-400' 
                      : index < currentStep 
                        ? 'bg-green-400' 
                        : 'bg-gray-600'
                  }`}
                />
              ))}
            </div>
            
            <div className="flex space-x-1 sm:space-x-2">
              {currentStep > 0 && (
                <button
                  onClick={prevStep}
                  className="flex items-center space-x-1 px-2 sm:px-3 py-1 bg-gray-700 hover:bg-gray-600 rounded text-xs sm:text-sm transition-colors"
                >
                  <ArrowLeft size={12} />
                  <span className="hidden sm:inline">Back</span>
                </button>
              )}
              
              <button
                onClick={nextStep}
                className="flex items-center space-x-1 px-2 sm:px-3 py-1 bg-blue-600 hover:bg-blue-700 rounded text-xs sm:text-sm font-medium transition-colors"
              >
                <span>
                  {currentStep === tourSteps.length - 1 ? 'Finish' : 'Next'}
                </span>
                {currentStep < tourSteps.length - 1 && <ArrowRight size={12} />}
              </button>
            </div>
          </div>
          
          <div className="mt-2 sm:mt-3 text-xs text-gray-400 text-center">
            Step {currentStep + 1} of {tourSteps.length}
          </div>
        </div>
      </div>
    </div>
  )
}